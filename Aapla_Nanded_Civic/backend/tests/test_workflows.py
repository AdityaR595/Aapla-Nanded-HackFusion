from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.database import get_session_factory
from app.models import User, AiAuditLog, Grievance
from app.services.security import create_access_token
from app.orchestration import engine
from app.services import store
import pytest

@pytest.fixture
def setup():
    store._mem.clear()
    with get_session_factory().begin() as db:
        from uuid import uuid4
        users=[]
        for role in ('admin','admin','citizen'):
            key=uuid4().hex
            u=User(user_code=key,username=key,full_name='Test',role=role)
            db.add(u); db.flush(); users.append({'Authorization':'Bearer '+create_access_token(u)})
    with TestClient(app) as c: yield c,users

def begin(c,h):
    r=c.post('/api/v1/workflows',headers=h,json={'text':'भ्रष्टाचार complaint 9876543210','taluka':'Nanded'})
    assert r.status_code==200,r.text
    return r.json()

def step(c,h,r,confirm=False):
    return c.post('/api/v1/workflows/'+r['id']+'/step',headers=h,json={'version':r['version'],'confirm':confirm})

def test_protected_workflow(setup):
    c,(h,other,citizen)=setup
    r=begin(c,h); path='/api/v1/workflows/'+r['id']
    assert c.get(path,headers=other).status_code==404
    assert c.get(path,headers=citizen).status_code==403
    assert step(c,h,r).status_code==409
    first=step(c,h,r,True); assert first.status_code==200
    assert step(c,h,r,True).status_code==409
    r=first.json()
    for _ in range(3):
        res=step(c,h,r); assert res.status_code==200; r=res.json()
    assert r['state']['status']=='human_review'
    assert r['state']['policy']['auto_close_authorized'] is False
    assert r['state']['evidence']==[]
    assert '9876543210' not in str(r)
    assert step(c,h,r).status_code==409
    with get_session_factory()() as db:
        logs=db.scalars(select(AiAuditLog).where(AiAuditLog.grievance_code==r['id'])).all()
        assert len(logs)==9 and all(x.actor=='AI_SYSTEM' for x in logs)
        assert not db.scalar(select(Grievance).where(Grievance.source_id==r['id']))

def test_failure_resume(setup,monkeypatch):
    c,(h,_,_)=setup; r=begin(c,h)
    original=engine.NODES['policy']
    def fail(db,s):
        s['evidence']=['bad']; raise RuntimeError('private error')
    monkeypatch.setitem(engine.NODES,'policy',fail)
    r=step(c,h,r,True).json()
    assert r['state']['status']=='retryable' and r['state']['next']=='policy'
    assert r['state']['evidence']==[] and 'private error' not in str(r)
    monkeypatch.setitem(engine.NODES,'policy',original)
    r=step(c,h,r).json(); assert r['state']['status']=='running'
    assert r['state']['next']=='investigate'

def test_routine_advisory(setup,monkeypatch):
    c,(h,_,_)=setup
    monkeypatch.setattr(engine,'classify',lambda _: {'category_id':'C001','confidence':0.95})
    r=c.post('/api/v1/workflows',headers=h,json={'text':'Pothole on road','taluka':'Nanded'}).json()
    for i in range(4):
        response=step(c,h,r,i==0); assert response.status_code==200; r=response.json()
    assert r['state']['status']=='advisory_complete'
    assert r['state']['policy']['auto_close_authorized'] is False
    assert any(x['agent']=='Action' for x in r['state']['trace'])

def test_real_graph_after_confirmation(setup):
    c,(h,_,_)=setup
    text="A pothole has developed near Lahan and two-wheelers are swerving around it."
    r=c.post('/api/v1/workflows',headers=h,json={'text':text,'taluka':'Ardhapur'}).json()
    assert not r['state']['evidence'] and text not in str(r)
    url='/api/v1/workflows/'+r['id']+'/run'
    assert c.post(url,headers=h,json={'version':0}).status_code==409
    data=c.post(url,headers=h,json={'version':0,'confirm':True}).json()
    assert data['version']==4 and data['state']['status']=='advisory_complete', data
    assert data['state']['analysis']['predictive']['completed_sample']>0
    assert data['state']['analysis']['memory']['cases']
    assert data['state']['analysis']['decision']['close'] is False
    assert c.post(url,headers=h,json={'version':0,'confirm':True}).status_code==409
    assert c.get(url[:-4],headers=h).json()==data


def test_confirmed_filing_is_idempotent(setup):
    c,(_,_,cit)=setup
    body={'consent_version':'1','title':'Demo concern','original_text':'Threat received at 9876543210',
          'ward':'Nanded','is_sensitive':True,'submission_key':'unique-demo-request-52'}
    one=c.post('/api/v1/grievances',headers=cit,json=body)
    assert one.status_code==201,one.text
    two=c.post('/api/v1/grievances',headers=cit,json=body)
    assert one.json()['id']==two.json()['id']
    from app.models import AgentRun
    with get_session_factory()() as db:
        run=db.get(AgentRun,one.json()['timeline'][0]['workflow_id'])
        assert run.state['confirmation']=='citizen_submission'
        assert run.state['status']=='human_review' and not run.state['evidence']
        assert '9876543210' not in str(run.state)
        logs=db.scalars(select(AiAuditLog).where(AiAuditLog.grievance_code==one.json()['id'],AiAuditLog.actor=='AI_SYSTEM')).all()
        assert len([x for x in logs if x.agent not in ("Action Engine","Intake summary")])==9
        assert len([x for x in logs if x.agent=="Intake summary"])==1
        assert len([x for x in logs if x.agent=="Action Engine"])==2


def test_langfuse_spans(monkeypatch):
    from app.orchestration import tracing
    from langfuse import Langfuse
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    sink=InMemorySpanExporter()
    sdk=Langfuse(public_key='pk-lf-synthetic-test',secret_key='sk-lf-test',base_url='http://127.0.0.1:1',
                 tracer_provider=TracerProvider(sampler=ALWAYS_ON),span_exporter=sink)
    monkeypatch.setattr(tracing,'client',lambda:sdk)
    monkeypatch.setenv('EXPORT_DEMO_TRACES','true')
    monkeypatch.setenv('LANGFUSE_BASE_URL','http://localhost:1')
    s={'trace':[],'status':'human_review','text':'PRIVATE_CASE'}
    engine.event(s,'Intake','DO_NOT_EXPORT')
    tracing.export(s)
    sdk.flush()
    spans=sink.get_finished_spans()
    assert {s.name for s in spans}=={'synthetic-grievance','Intake'}
    assert len({s.context.trace_id for s in spans})==1
    assert 'PRIVATE_CASE' not in str([dict(x.attributes) for x in spans])
    assert 'DO_NOT_EXPORT' not in str([dict(x.attributes) for x in spans])
    sdk.shutdown()


def test_failed_analysis_does_not_drop_filing(setup, monkeypatch):
    c, (_,_,cit) = setup
    def fail(*args):
        raise TimeoutError('private diagnostic')
    monkeypatch.setattr(engine, 'analyse',fail)
    r=c.post('/api/v1/grievances',headers=cit,json={'title':'Service request','consent_version':'1',
        'original_text':'A pothole has developed near Lahan and two-wheelers are swerving around it.', 'ward':'Ardhapur'})
    assert r.status_code==201 and r.json()['needsHumanReview'] and r.json()['isSensitive']
    assert 'ANALYSIS_UNAVAILABLE' in r.json()['aiMeta']['policyGateReasons']
    assert 'private diagnostic' not in r.text


def test_postgres_same_checkpoint_concurrent(setup):
    from app.database import get_engine
    from concurrent.futures import ThreadPoolExecutor
    if get_engine().dialect.name != 'postgresql':
        pytest.skip('PostgreSQL concurrency test')
    c,(h,_,_)=setup
    initial=begin(c,h)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _: step(c,h,initial,True).status_code, range(2)))
    assert sorted(results)==[200,409]


@pytest.mark.parametrize("taluka, severity, review, expect_citations", [
    ("Ardhapur", "unknown", False, True),
    (None, "unknown", True, True),
    ("Ardhapur", "hazard", True, False),
])
def test_draft_and_filing_use_same_policy_and_precedents(setup, taluka, severity, review, expect_citations):
    from datetime import datetime
    from app.models import HistoricalCase

    client, (_, _, citizen) = setup
    text = "A pothole has developed near Lahan and two-wheelers are swerving around it."
    details = {"ward": taluka, "reported_severity": severity}
    draft_response = client.post("/api/v1/ai/intake", headers=citizen, json={"text": text, **details})
    assert draft_response.status_code == 200, draft_response.text
    draft = draft_response.json()
    filed_response = client.post("/api/v1/grievances", headers=citizen, json={
        "original_text": text, "title": draft["title"], "consent_version": "1", **details,
        "department": "Client-supplied department", "priority": "Low", "sla_hours": 1,
    })
    assert filed_response.status_code == 201, filed_response.text
    filed = filed_response.json()
    assert filed["department"] == draft["department"] == "Public Works Department"
    assert filed["category"] == draft["category"]
    assert filed["priority"] == draft["priority"]
    assert filed["needsHumanReview"] == draft["needs_human_review"] == review
    deadline_hours = (datetime.fromisoformat(filed["slaDeadline"]) - datetime.fromisoformat(filed["createdAt"])).total_seconds() / 3600
    assert deadline_hours == pytest.approx(draft["sla_hours"], abs=.01)
    assert filed["aiMeta"]["policyGateReasons"] == draft["policy_gate_reasons"]
    guidance = filed["aiMeta"]["ragGuidance"]
    assert guidance == draft["rag_guidance"]
    assert bool(guidance) == expect_citations
    if guidance:
        with get_session_factory()() as db:
            for citation in guidance["citations"]:
                source = db.get(HistoricalCase, citation["id"])
                assert not source.sensitive and not source.identity_hiding
                assert citation["resolution_date"] == source.resolution_date.isoformat()
                assert any(f'[{citation["id"]}]' in observation for observation in guidance["observations"])
