"""Bounded supervisor with durable step checkpoints; no external inference or live writes."""
from datetime import datetime, timezone
from uuid import uuid4
from copy import deepcopy
from pydantic import BaseModel, Field
from sqlalchemy import update, select
from fastapi import HTTPException
from app.models import AgentRun, AiAuditLog, CivicJurisdiction
from app.agents.dataset import classify
from app.policies.safety import detect_sensitive_grievance, check_prompt_injection, redact_pii
from app.services.civic_data import resolve_policy, key
from .graph import analyse
from .tracing import export
import json

class Intake(BaseModel):
    text: str = Field(min_length=3, max_length=4000)
    taluka: str = Field(min_length=1, max_length=100)
    sensitive: bool = False

# Raw complaint is used only during start; never persisted in this experimental graph.
def event(state, agent, reason, model='deterministic-v1', confidence=None):
    state['trace'].append(dict(actor='AI_SYSTEM', agent=agent, model=model, confidence=confidence,
        timestamp=datetime.now(timezone.utc).isoformat(), reasoning=reason))

def draft(db, payload):
    from app.services.agent_guard import allowed
    match = classify(redact_pii(payload.text)) if allowed(db,"Intake","classify") else None
    protected = payload.sensitive or detect_sensitive_grievance(payload.text)
    injection = check_prompt_injection(payload.text)
    if injection:allowed(db,"Intake","execute instructions",source="report")
    category = match['category_id'] if match else None
    confidence = match['confidence'] if match else None
    policy = resolve_policy(db, category, payload.taluka, confidence, protected, injection)
    # Only IDs and scores are retained; no free-text complaint or location in traces.
    evidence = []
    canonical_taluka = db.scalar(select(CivicJurisdiction.taluka).where(CivicJurisdiction.taluka_key == key(payload.taluka)).limit(1))
    s = dict(status='awaiting_confirmation', category_id=category, confidence=confidence,
             taluka=canonical_taluka, sensitive=protected, injection=injection, evidence=evidence, trace=[], next='policy')
    event(s,'Supervisor','Workflow initialized')
    event(s,'Intake','Local calibrated classifier proposed category' if match else 'Classifier abstained','civic-tfidf-logreg-temperature-v2',confidence)
    if not policy['requires_human_review']:
        from app.agents.semantic import embedding
        s['_query_vector']=embedding(redact_pii(payload.text))
    s["sensitive"] = policy["sensitive"]
    return s


def start(db, owner, payload):
    s = draft(db, payload)
    row=AgentRun(id=str(uuid4()),owner_id=owner,version=0,state=s)
    db.add(row)
    audit(db,row.id,s['trace'])
    db.commit()
    return row

def audit(db, run_id, events):
    for e in events:
        db.add(AiAuditLog(log_code=uuid4().hex,grievance_code=run_id,agent=e['agent'],decision=json.dumps(e),human_approval='Not an authorization',actor='AI_SYSTEM'))

def policy_node(db,s):
    p=resolve_policy(db,s['category_id'],s['taluka'],s['confidence'],s['sensitive'],s['injection'])
    s['policy']=p
    if p['requires_human_review']:
        s['evidence']=[]
        s.pop("_query_vector",None)
    event(s,'Safety & Policy',','.join(p['reason_codes']) or 'Routine candidate; closure not authorized')
    s['next']='investigate'

def investigate(db,s,query=None):
    result = analyse(db,s,query)
    s.pop("_query_vector",None)
    result.pop("references", None)
    record_analysis(s, result)

def record_analysis(s, result):
    s["analysis"] = result
    s["evidence"] = result.get("memory",{}).get("cases",[])
    for label, branch, description in (
        ("Case Memory","memory","Latent semantic precedents, supporting evidence only"),
        ("Incident Intelligence","incident","Recent same-area reports; exact grouping evaluated separately on filing"),
        ("Predictive Intelligence","predictive","Conditional historical survival forecast; unavailable if insufficient support"),
        ("Jurisdiction & Priority","jurisdiction","Checked department, jurisdiction and priority")):
        event(s,label,description if branch in result else "Skipped by safety gate","langgraph-intelligence-v2")
    s["next"]="governance"


def governance(db,s):
    # Re-read current policy, not the previous recommendation.
    p=resolve_policy(db,s['category_id'],s['taluka'],s['confidence'],s['sensitive'],s['injection'])
    s['policy']=p
    if p['requires_human_review'] or s.get('analysis',{}).get('decision',{}).get('review',True):
        s['evidence']=[]
        s.pop("analysis", None)
        p["requires_human_review"]=True
        p["routine_candidate"]=False
    event(s,'Governance & Verification','Human review required' if p['requires_human_review'] else 'Policy allows advisory routing; verified case actions require filing')
    s['next']='action'

def action(db,s):
    event(s,'Action','Plan prepared; playground does not mutate cases')
    s['status']='human_review' if s['policy']['requires_human_review'] else 'advisory_complete'
    s['next']=None
    s.pop('_query_vector',None)

NODES={'policy':policy_node,'investigate':investigate,'governance':governance,'action':action}

def advance(db,row,version,confirm=False):
    if row.version != version: raise HTTPException(409,'Stale workflow version')
    s=deepcopy(row.state); before=len(s['trace'])
    if s['status']=='awaiting_confirmation':
        if not confirm: raise HTTPException(409,'Confirmation required')
        s['status']='running'
    elif s['status'] not in ('running','retryable') or confirm:
        raise HTTPException(409,'Invalid workflow transition')
    try:
        candidate=deepcopy(s)
        NODES[s['next']](db,candidate)
        s=candidate
        if s['status']=='retryable': s['status']='running'
    except Exception:
        db.rollback()
        s['status']='retryable'
        event(s,'Supervisor','Step failed; retry same checkpoint')
    result=db.execute(update(AgentRun).where(AgentRun.id==row.id,AgentRun.version==version).values(state=s,version=version+1))
    if result.rowcount!=1:
        db.rollback(); raise HTTPException(409,'Concurrent workflow update')
    audit(db,row.id,s['trace'][before:]); db.commit(); db.refresh(row)
    if not s['next']:
        url=export(s)
        if url:
            try:
                row.state={**row.state,"langfuse_trace_url":url}
                db.commit();db.refresh(row)
            except Exception:
                db.rollback();db.refresh(row)
    return row


def run_to_gate(db, row, version, confirm):
    # Commit one durable checkpoint per stage. A retry never repeats a committed stage.
    for _ in range(len(NODES)):
        row = advance(db,row,version,confirm)
        if row.state["status"] != "running":
            return row
        version += 1
        confirm = False
    return row


def confirmed_filing(db, owner, advice, code):
    """Record the exact analysis that governed this filing in its transaction."""
    policy = advice["_policy"]
    s = dict(status="running", category_id=advice["category_id"], confidence=advice["confidence"],
             sensitive=advice["is_sensitive"], injection=advice["injection_flagged"],
             policy=policy, evidence=[], trace=[], next="investigate")
    event(s, "Supervisor", "Citizen confirmed filing")
    event(s, "Intake", "Evaluated confirmed complaint", confidence=advice["confidence"])
    event(s, "Intake summary", "Advisory summary or local fallback", model=advice["intake_engine"])
    event(s, "Safety & Policy", ", ".join(policy["reason_codes"]) or "Advisory routing under current policy")
    record_analysis(s, advice["_analysis"])
    event(s, "Governance & Verification", "Human review required" if policy["requires_human_review"] else "Advisory routing under current policy")
    action(db, s)
    s["trace"][-1]["reasoning"] = "Policy-controlled action prepared for atomic filing transaction"
    s["confirmation"] = "citizen_submission"
    run = AgentRun(id=str(uuid4()), owner_id=owner, version=4, state=s)
    db.add(run)
    audit(db, code, s["trace"])
    return run
