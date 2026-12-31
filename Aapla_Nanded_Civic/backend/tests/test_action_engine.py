"""5.3 tests exercise API, database and simulated receiver effects, not stubs."""
import base64,io
from datetime import timedelta
from uuid import uuid4
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from app.main import app
from app.database import get_session_factory
from app.models import (User,Grievance,CaseAction,CaseEscalation,ActionDelivery,MockDeliveryReceipt,AgentRun,AiAuditLog)
from app.services.security import create_access_token
from app.services import store,action_engine as ae
from app.services.sla_jobs import refresh_sla
G="/api/v1/grievances"
A="/api/v1/actions"
def login(role,dept=None):
    key=uuid4().hex
    with get_session_factory().begin() as db:
        u=User(user_code=key,username=key,full_name="Action Test",role=role,department_name=dept)
        db.add(u);db.flush()
        return {"Authorization":"Bearer "+create_access_token(u)}
def file(c,h,sensitive=False,text=None,lat=19.42,lng=77.48):
    body=dict(title="Action test",original_text=text or "A pothole has developed near Lahan and two-wheelers are swerving around it.",ward="Ardhapur",lat=lat,lng=lng,consent_version="1",submission_key=uuid4().hex,is_sensitive=sensitive)
    r=c.post(G,headers=h,json=body);assert r.status_code==201,r.text
    return r.json(),body
def photo():
    b=io.BytesIO();Image.new("RGB",(12,12),"blue").save(b,"JPEG")
    return "data:image/jpeg;base64,"+base64.b64encode(b.getvalue()).decode()
def event_kinds(c,h):return [e["kind"] for e in c.get(A+"/inbox",headers=h).json()]
def test_routing_notifications_and_private_mock_receipts():
    store._mem.clear()
    with TestClient(app) as c:
        citizen,other,admin=login("citizen"),login("citizen"),login("admin")
        g,body=file(c,citizen)
        assert not g["needsHumanReview"],g
        assert "ROUTED" in event_kinds(c,citizen)
        notices=c.get(A+"/inbox",headers=citizen).json()
        assert c.post(A+"/inbox/"+notices[0]["id"]+"/read",headers=other).status_code==404
        assert c.post(A+"/inbox/"+notices[0]["id"]+"/read",headers=citizen).status_code==200
        assert c.get(A+"/inbox",headers=citizen).json()[0]["read_at"]
        assert c.get(A+"/inbox",headers=other).json()==[]
        assert c.get(A+"/dashboard",headers=citizen).status_code==403
        assert c.post(A+"/process",headers=citizen).status_code==403
        retry=c.post(G,headers=citizen,json=body);assert retry.json()["id"]==g["id"]
        with get_session_factory()() as db:
            run=db.get(AgentRun,g["timeline"][0]["workflow_id"])
            assert run.state["applied_action"]["kind"]=="ROUTED"
            ref=db.scalar(select(Grievance.id).where(Grievance.source_id==g["id"]))
            acts=db.scalars(select(CaseAction).where(CaseAction.grievance_id==ref,CaseAction.kind=="ROUTED")).all()
            assert len(acts)==1
            action_id=acts[0].id
        for _ in range(10):
            result=c.post(A+"/process",headers=admin);assert result.status_code==200,result.text
            if not result.json()["outbox"]["processed"]:break
        with get_session_factory()() as db:
            deliveries=db.scalars(select(ActionDelivery).where(ActionDelivery.action_id==action_id)).all()
            assert {d.channel for d in deliveries}=={"email","whatsapp","webhook"}
            for d in deliveries:
                receipt=db.get(MockDeliveryReceipt,d.id)
                assert d.state=="simulated" and d.attempts==1 and receipt
                assert g["id"] not in str(receipt.payload) and citizen["Authorization"] not in str(receipt.payload)
        assert not any(x["reference"]==g["id"] for x in c.get(A+"/dashboard",headers=login("officer","No such department")).json()["events"])

def test_sensitive_hold_and_routine_resolution():
    store._mem.clear()
    with TestClient(app) as c:
        citizen,admin=login("citizen"),login("admin")
        g,_=file(c,citizen,True,text="Threat received at 9876543210",lat=None,lng=None)
        assert g["isSensitive"] and "REVIEW_QUEUED" in event_kinds(c,citizen)
        evidence=dict(after_photo=photo(),note="I verified the repair on site.",attested=True)
        assert c.post(G+"/"+g["id"]+"/routine-verify",headers=admin,json=evidence).status_code==409
        assert c.post(G+"/"+g["id"]+"/citizen-confirm",headers=citizen,json={"resolved":True}).status_code==409
        with get_session_factory()() as db:
            ids=select(CaseAction.id).join(Grievance).where(Grievance.source_id==g["id"])
            assert db.scalar(select(func.count()).select_from(ActionDelivery).where(ActionDelivery.action_id.in_(ids)))==0
        routine,_=file(c,citizen,lat=19.30,lng=77.40)
        ref=G+"/"+routine["id"]
        assert c.post(ref+"/routine-verify",headers=login("officer","Other department"),json=evidence).status_code==403
        assert c.post(ref+"/routine-verify",headers=admin,json={**evidence,"attested":False}).status_code==422
        assert c.post(ref+"/routine-verify",headers=admin,json={**evidence,"after_photo":"data:image/jpeg;base64,"+"X"*100}).status_code==422
        r=c.post(ref+"/routine-verify",headers=login("officer",routine["department"]),json=evidence)
        assert r.status_code==200,r.text
        assert r.json()["status"]=="Officer Verified"
        assert c.post(ref+"/routine-verify",headers=admin,json=evidence).status_code==409
        r=c.post(ref+"/citizen-confirm",headers=citizen,json={"resolved":True})
        assert r.status_code==200 and r.json()["status"]=="Citizen Resolved",r.text
        assert "ROUTINE_FINALIZED" in event_kinds(c,citizen)
        r=c.post(ref+"/citizen-confirm",headers=citizen,json={"resolved":False,"comment":"Still unsafe"})
        assert r.status_code==200 and r.json()["status"]=="Reopened",r.text
        assert "REOPENED" in event_kinds(c,citizen)

def test_group_independence_escalation_and_ack():
    store._mem.clear()
    with TestClient(app) as c:
        a,b,admin=login("citizen"),login("citizen"),login("admin")
        x,_=file(c,a,lat=19.52,lng=77.40);y,_=file(c,b,lat=19.52,lng=77.40)
        assert x["incidentId"]==y["incidentId"]
        assert "GROUP_UPDATE" in event_kinds(c,a)
        assert x["id"] not in str(c.get(A+"/inbox",headers=b).json())
        with get_session_factory().begin() as db:
            row=db.scalar(select(Grievance).where(Grievance.source_id==y["id"]))
            row.sla_deadline=ae.now()-timedelta(days=1)
        # Real forecast: a future deadline only an hour after filing, no breach yet.
        with get_session_factory().begin() as db:
            row=db.scalar(select(Grievance).where(Grievance.source_id==x["id"]))
            row.sla_deadline=ae.now()+timedelta(hours=1)
        refresh_sla();refresh_sla()
        items=c.get(A+"/dashboard",headers=admin).json()["escalations"]
        predicted=[e for e in items if e["reference"]==x["id"] and e["reason"]=="PREDICTIVE_ALERT"]
        assert len(predicted)==1,items
        assert not any(e["reference"]==x["id"] and e["reason"]=="DEADLINE_BREACHED" for e in items)
        events=[e for e in items if e["reference"]==y["id"] and e["reason"]=="DEADLINE_BREACHED"]
        assert len(events)==1,items
        path=A+"/escalations/"+events[0]["id"]+"/ack"
        assert c.post(path,headers=login("officer","Other department")).status_code==404
        officer=login("officer",y["department"])
        assert c.post(path,headers=officer).json()["state"]=="acknowledged"
        assert c.post(path,headers=officer).json()["state"]=="acknowledged"
        assert event_kinds(c,b).count("ESCALATION_ACK")==1
        assert c.get(G,headers=a).json()["items"][0]["status"]=="Submitted"

def test_retry_and_redacted_trace(monkeypatch):
    store._mem.clear()
    with TestClient(app) as c:
        h,admin=login("citizen"),login("admin");g,_=file(c,h,lat=19.62,lng=77.40)
        orig=ae._mock_tool
        monkeypatch.setattr(ae,"_mock_tool",lambda *args: (_ for _ in ()).throw(RuntimeError("private error")))
        for _ in range(15):
            if not ae.dispatch_pending()["processed"]:break
        with get_session_factory().begin() as db:
            items=db.scalars(select(ActionDelivery).join(CaseAction).join(Grievance).where(Grievance.source_id==g["id"])).all()
            assert items and all(d.state=="pending" and d.attempts==1 and d.last_error=="mock_adapter_failure" and db.get(MockDeliveryReceipt,d.id) is None for d in items)
            for d in items:d.next_attempt_at=ae.now()-timedelta(seconds=1)
        monkeypatch.setattr(ae,"_mock_tool",orig)
        ae.dispatch_pending()
        with get_session_factory()() as db:
            items=db.scalars(select(ActionDelivery).join(CaseAction).join(Grievance).where(Grievance.source_id==g["id"])).all()
            assert all(d.state=="simulated" and d.attempts==2 for d in items)
        run=c.post("/api/v1/workflows",headers=admin,json={"text":"Threat received at 9876543210","taluka":"Nanded"}).json()
        share=A+"/demo-traces/"+run["id"]+"/share"
        assert c.post(share,headers=admin).status_code==404
        assert c.post("/api/v1/workflows/"+run["id"]+"/run",headers=admin,json={"version":run["version"],"confirm":True}).status_code==200
        assert c.post(share,headers=login("admin")).status_code==404
        path=c.post(share,headers=admin).json()["path"]
        r=c.get("/api/v1"+path)
        assert r.status_code==200 and "Safety &amp; Policy" in r.text and "9876543210" not in r.text and run["id"] not in r.text
