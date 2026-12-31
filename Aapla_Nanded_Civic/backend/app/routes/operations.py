"""District operational controls. No provider keys or personally identifying metrics."""
from datetime import datetime,timezone
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app import config
from app.database import get_db
from app.models import PrivacyRequest,User,ActionDelivery,Grievance
from app.services import store,identity,notification_relay
from app.services.security import require_roles
from app.services.civic_data import knowledge_source
from app.policies.safety import redact_pii
router=APIRouter(prefix="/api/v1",tags=["Production operations"])
citizen=require_roles("citizen")
admin=require_roles("admin")

class RequestBody(BaseModel):
    purpose:Literal["correction","erasure_review","consent_withdrawal","access_help"]
    note:str=Field(min_length=3,max_length=1500)
class ReviewBody(BaseModel):
    state:Literal["under_review","completed","declined"]
    decision:str=Field(min_length=12,max_length=1500)

def officer_permission(user):
    if identity.enabled() and not user.can_review_sensitive:raise HTTPException(403,"Privacy officer permission required")
def view(row,staff=False):
    result={"id":row.id,"purpose":row.purpose,"state":row.state,"note":row.note,"decision":row.decision,"created_at":row.created_at,"reviewed_at":row.reviewed_at}
    if staff:result["owner_id"]=row.owner_id
    return result

@router.get("/privacy/requests")
def own_requests(user:User=Depends(citizen),db:Session=Depends(get_db)):
    return [view(r) for r in db.scalars(select(PrivacyRequest).where(PrivacyRequest.owner_id==user.id).order_by(PrivacyRequest.created_at.desc()).limit(100))]

@router.post("/privacy/requests",status_code=201,dependencies=[Depends(store.limiter("privacy-request",5,3600))])
def create_request(body:RequestBody,user:User=Depends(citizen),db:Session=Depends(get_db)):
    prior=db.scalar(select(PrivacyRequest).where(PrivacyRequest.owner_id==user.id,PrivacyRequest.purpose==body.purpose,PrivacyRequest.state.in_(["open","under_review"])).limit(1))
    if prior:raise HTTPException(409,"You already have an active request of this type.")
    row=PrivacyRequest(id=str(uuid4()),owner_id=user.id,purpose=body.purpose,note=redact_pii(body.note))
    db.add(row)
    if body.purpose=="consent_withdrawal":
        user.notify_email=False;user.notify_whatsapp=False
    identity.audit(db,user,"Citizen privacy request opened; optional communications disabled where requested")
    db.commit();db.refresh(row);return view(row)

@router.get("/ops/privacy-requests")
def pending_privacy(user:User=Depends(admin),db:Session=Depends(get_db),offset:int=Query(0,ge=0,le=100000)):
    officer_permission(user)
    return [view(r,True) for r in db.scalars(select(PrivacyRequest).order_by(PrivacyRequest.created_at.desc()).offset(offset).limit(100))]

@router.post("/ops/privacy-requests/{request_id}/review")
def review_privacy(request_id:str,body:ReviewBody,user:User=Depends(admin),db:Session=Depends(get_db)):
    officer_permission(user)
    row=db.scalar(select(PrivacyRequest).where(PrivacyRequest.id==request_id).with_for_update())
    if not row:raise HTTPException(404,"Request not found")
    if row.state in ("completed","declined"):raise HTTPException(409,"Request already finalized")
    row.state=body.state;row.decision=redact_pii(body.decision);row.reviewer_id=user.id;row.reviewed_at=datetime.now(timezone.utc)
    identity.audit(db,user,"Privacy request reviewed: "+row.state)
    db.commit();return view(row,True)

@router.get("/ops/status")
def status(user:User=Depends(admin),db:Session=Depends(get_db)):
    # Presence isn't provider certification; show verified worker activity independently.
    officer_permission(user)
    statuses={state:n for state,n in db.execute(select(ActionDelivery.state,func.count()).group_by(ActionDelivery.state))}
    return {"environment":"preview" if config.PREVIEW else "development" if config.DEV else "production",
      "auth_provider":config.AUTH_PROVIDER,"knowledge_source":knowledge_source(db) or "unavailable",
      "llm":config.LLM_PROVIDER,"asr":config.ASR_PROVIDER,
      "notification_channels":{k:bool(notification_relay.endpoint(k)) for k in ("email","whatsapp","webhook")},
      "private_trace_configured":bool(config.E("LANGFUSE_PUBLIC_KEY") and config.E("LANGFUSE_SECRET_KEY") and config.E("EXPORT_PRIVATE_TRACES")=="true"),
      "worker_heartbeat":{k:store.get("ops:last:"+k) for k in ("sla","delivery","maintenance")},
      "delivery_counts":statuses,"provider_live_verified":False}
