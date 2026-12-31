"""Role-scoped action centre and opt-in, redacted demo trace."""
import secrets
from datetime import timedelta
from html import escape
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import DEV
from app.database import get_db
from app.models import (User, Grievance, Department, CaseAction, CaseNotification,
    CaseEscalation, ActionDelivery, DemoTraceShare, AgentRun)
from app.services.security import get_current_user, require_roles
from app.services.action_engine import MESSAGES, digest, now, emit, dispatch_pending
from app.services.sla_jobs import refresh_sla

router=APIRouter(prefix="/api/v1/actions",tags=["Action engine"])
staff=require_roles("admin","officer")
admin=require_roles("admin")
from app.services.access import case_scope
from app.routes.grievances import _can_see
def scope(stmt,user):
    if user.role=="officer":
        stmt=stmt.join(Department,Grievance.department_id==Department.id).where(Department.name==user.department_name)
    return case_scope(stmt,user)

def inbox_query(user):
    s=select(CaseNotification,CaseAction,Grievance).join(CaseAction,CaseNotification.action_id==CaseAction.id).join(Grievance,CaseAction.grievance_id==Grievance.id).where(CaseNotification.recipient_id==user.id)
    if user.role=="citizen":return s.where(Grievance.citizen_id==user.id)
    if user.role=="worker":return case_scope(s.where(Grievance.assigned_worker_id==user.id),user)
    if user.role=="officer":return case_scope(s.join(Department,Grievance.department_id==Department.id).where(Department.name==user.department_name),user)
    if user.role=="admin":return case_scope(s,user)
    return s.where(False)

def event_view(a,g):
    return dict(id=a.id,reference=g.source_id,kind=a.kind,message=MESSAGES[a.kind],
                status=a.case_status,actor=a.actor,created_at=a.created_at)

@router.get("/inbox")
def inbox(limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    return [dict(event_view(a,g),id=n.id,read_at=n.read_at) for n,a,g in db.execute(inbox_query(user).order_by(CaseNotification.created_at.desc(),CaseNotification.id).offset(offset).limit(limit))]

@router.post("/inbox/{notice_id}/read")
def read(notice_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    row=db.execute(inbox_query(user).where(CaseNotification.id==notice_id)).first()
    if not row:raise HTTPException(404,"Notification not found")
    n=row[0]
    if not n.read_at:n.read_at=now();db.commit()
    return {"read":True}

@router.get("/dashboard")
def dashboard(limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user:User=Depends(staff),db:Session=Depends(get_db)):
    events=scope(select(CaseAction,Grievance).join(Grievance,CaseAction.grievance_id==Grievance.id),user)
    deliveries=scope(select(ActionDelivery,CaseAction,Grievance).join(CaseAction,ActionDelivery.action_id==CaseAction.id).join(Grievance,CaseAction.grievance_id==Grievance.id),user)
    escalations=scope(select(CaseEscalation,Grievance).join(Grievance,CaseEscalation.grievance_id==Grievance.id),user)
    return {"events":[event_view(a,g) for a,g in db.execute(events.order_by(CaseAction.created_at.desc(),CaseAction.id).offset(offset).limit(limit))],
            "deliveries":[dict(id=d.id,reference=g.source_id,kind=a.kind,channel=d.channel,state=d.state,attempts=d.attempts,created_at=d.created_at) for d,a,g in db.execute(deliveries.order_by(ActionDelivery.created_at.desc(),ActionDelivery.id).offset(offset).limit(limit))],
            "escalations":[dict(id=e.id,reference=g.source_id,reason=e.reason,message=MESSAGES[e.reason],state=e.state,created_at=e.created_at) for e,g in db.execute(escalations.order_by(CaseEscalation.created_at.desc(),CaseEscalation.id).offset(offset).limit(limit))],
            "simulation_enabled":DEV}

@router.post("/escalations/{escalation_id}/ack")
def ack(escalation_id:str,user:User=Depends(staff),db:Session=Depends(get_db)):
    row=db.get(CaseEscalation,escalation_id)
    if not row:raise HTTPException(404,"Escalation not found")
    g=db.scalar(select(Grievance).where(Grievance.id==row.grievance_id).with_for_update())
    if not g or not _can_see(user,g):
        raise HTTPException(404,"Escalation not found")
    db.refresh(row,with_for_update=True)
    if row.state=="open":
        row.state="acknowledged";row.acknowledged_by=user.id;row.acknowledged_at=now()
        emit(db,g,"ESCALATION_ACK",dedupe=row.id)
        db.commit()
    return {"state":row.state}

@router.post("/process")
def process(user:User=Depends(admin)):
    if not DEV:raise HTTPException(404,"Preview control unavailable")
    return {"sla":refresh_sla(),"outbox":dispatch_pending()}

@router.post("/demo-traces/{run_id}/share")
def share(run_id:str,user:User=Depends(admin),db:Session=Depends(get_db)):
    if not DEV:raise HTTPException(404,"Demo trace sharing disabled")
    run=db.get(AgentRun,run_id)
    if not run or run.owner_id!=user.id or run.state.get("confirmation")=="citizen_submission" or run.state.get("next") or run.state.get("status") not in ("human_review","advisory_complete"):
        raise HTTPException(404,"Completed demo run not found")
    snapshot={"status":run.state["status"],"trace":[{"stage":t["agent"],"model":t["model"]} for t in run.state["trace"]]}
    token=secrets.token_urlsafe(32)
    db.add(DemoTraceShare(token_hash=digest(token),owner_id=user.id,snapshot=snapshot,expires_at=now()+timedelta(hours=24)))
    db.commit()
    from app.orchestration.tracing import export
    public_url=export(run.state,public=True)
    return {"path":"/actions/demo-traces/"+token,"expires_in_hours":24,"langfuse_trace_url":public_url}

@router.get("/demo-traces/{token}",response_class=HTMLResponse)
def public_trace(token:str,db:Session=Depends(get_db)):
    if not DEV:raise HTTPException(404,"Trace not found")
    row=db.scalar(select(DemoTraceShare).where(DemoTraceShare.token_hash==digest(token),DemoTraceShare.expires_at>now()))
    if not row:raise HTTPException(404,"Trace not found or expired")
    steps="".join("<li><strong>"+escape(t["stage"])+"</strong> — "+escape(t["model"])+"</li>" for t in row.snapshot["trace"])
    html="<html lang='en'><head><meta charset='utf-8'><title>Aapla Nanded | Demo trace</title></head><body><h1>Redacted agent demo trace</h1><p>Advisory playground only; no actual case data or actions. Expires in 24 hours.</p><p>Result: "+escape(row.snapshot["status"])+"</p><ol>"+steps+"</ol></body></html>"
    return HTMLResponse(html,headers={"Content-Security-Policy":"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"})

# Separate, explicit consent; existing account email is NOT proof of ownership.
from pydantic import BaseModel, Field
from app.services import notification_relay, store, identity
from app.services.security import verify_secret,hash_secret
from app import config
citizen=require_roles("citizen")

class Preferences(BaseModel):
    whatsapp:bool=False
    email:bool=False

class EmailCode(BaseModel):
    code:str=Field(pattern=r"^\d{6}$")

@router.get("/preferences")
def preferences(user:User=Depends(citizen)):
    return {"whatsapp":user.notify_whatsapp,"email":user.notify_email,
            "email_verified":bool(user.email and user.notification_email_verified==user.email),
            "email_available":not DEV and bool(notification_relay.endpoint("email")),
            "whatsapp_available":not DEV and bool(notification_relay.endpoint("whatsapp"))}

@router.post("/preferences")
def set_preferences(body:Preferences,user:User=Depends(citizen),db:Session=Depends(get_db)):
    if body.whatsapp and (DEV or not user.provider_subject or user.auth_provider!="supabase" or not notification_relay.endpoint("whatsapp")):
        raise HTTPException(409,"Verified mobile and configured WhatsApp delivery required")
    if body.email and (DEV or not user.email or user.notification_email_verified!=user.email or not notification_relay.endpoint("email")):
        raise HTTPException(409,"Verified email and configured delivery required")
    user.notify_whatsapp=body.whatsapp;user.notify_email=body.email
    identity.audit(db,user,"Notification preferences updated");db.commit()
    return preferences(user)

@router.post("/preferences/email/start",dependencies=[Depends(store.limiter("email-proof",5,600))])
def email_start(user:User=Depends(citizen)):
    if DEV or not notification_relay.endpoint("email") or not user.email or "@" not in user.email:
        raise HTTPException(409,"Email verification unavailable")
    store.limit("email-user:"+str(user.id),3,900)
    code=f"{secrets.randbelow(1000000):06d}"
    key="email-proof:"+str(user.id)
    store.put(key,hash_secret(user.email+":"+code),300)
    try:notification_relay.send("email",{"type":"email_verification","recipient":user.email,"code":code,"expires_seconds":300},secrets.token_hex(24))
    except Exception:
        store.take(key);raise HTTPException(503,"Email delivery unavailable")
    return {"sent":True}

@router.post("/preferences/email/verify",dependencies=[Depends(store.limiter("email-verify",20,600))])
def email_verify(body:EmailCode,user:User=Depends(citizen),db:Session=Depends(get_db)):
    store.limit("email-verify-user:"+str(user.id),5,300)
    key="email-proof:"+str(user.id)
    saved=store.get(key)
    if DEV or not saved or not user.email or not verify_secret(user.email+":"+body.code,saved) or not store.take(key):
        raise HTTPException(401,"Invalid or expired email code")
    user.notification_email_verified=user.email
    identity.audit(db,user,"Notification email ownership verified");db.commit()
    return {"verified":True}
