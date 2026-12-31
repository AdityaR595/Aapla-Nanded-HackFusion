"""Server-authorized actions only. Never executes instructions from free text or an LLM.
Transaction boundary belongs to caller: case change, audit, event and outbox commit together.
"""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from sqlalchemy import select, text
from app.config import DEV
from app.models import (CaseAction, CaseNotification, ActionDelivery, MockDeliveryReceipt,
    CaseEscalation, Grievance, User, CivicDepartment, Department, AiAuditLog, DatasetManifest)
from app.services.civic_data import resolve_policy,knowledge_source
from app.policies.safety import check_prompt_injection, detect_sensitive_grievance
from app.services import notification_relay

MESSAGES={
    "SUPERVISOR_REVIEW":"Supervisor review requested. Check Departments for the next deadline.",
    "SENIOR_REVIEW":"Senior officer review requested. Check the next deadline.",
    "INTERVENTION":"Senior escalation exhausted. Human intervention is required.",
    "LOOP_STOPPED":"Repeated hand-off stopped. Senior officer review required.",
    "URGENT_REMINDER":"Urgent case awaiting a reply. Human follow-up requested. Please review the evidence.",
    "REPLY_REMINDER":"Please check your case for information requests or evidence awaiting review. Your case stays open.",
 "POLICY_UPDATED":"Policy updated. Check the new owner, deadline and required details in your case.",
 "ROUTED":"Your confirmed complaint has been routed to the responsible department.",
 "REVIEW_QUEUED":"Your complaint is awaiting authorized human review.",
 "ROUTING_UPDATED":"An authorized officer updated the case routing.",
 "ASSIGNED":"A field work order has been issued.",
 "WORK_STARTED":"Field work has started.",
 "WORK_COMPLETED":"Completion evidence was submitted for officer verification.",
 "PROOF_VERIFIED":"Repair evidence was verified. Please review and confirm or dispute.",
 "PROOF_RETURNED":"The officer requested additional work or evidence.",
 "ROUTINE_VERIFIED":"Verified existing resolution is ready for your confirmation.",
 "ROUTINE_FINALIZED":"Your explicit confirmation finalized the verified routine resolution.",
 "CITIZEN_RESOLVED":"Your grievance has been closed with your confirmation.",
 "REOPENED":"Your grievance has been reopened and is awaiting officer review.",
 "GROUP_UPDATE":"A related incident has an update. Your own reference and status remain independent.",
 "PREDICTIVE_ALERT":"A pre-deadline SLA concern has been flagged for officer review.",
 "DEADLINE_BREACHED":"The SLA deadline has passed; officer review has been requested.",
 "PRIORITY_REVIEW":"This case requires urgent authorized human attention.",
 "ESCALATION_ACK":"An authorized officer acknowledged the escalation."
}
GROUP_KINDS={"ASSIGNED","WORK_STARTED","WORK_COMPLETED","PROOF_VERIFIED","PROOF_RETURNED","ROUTINE_VERIFIED",
             "ROUTINE_FINALIZED","CITIZEN_RESOLVED","REOPENED","ROUTING_UPDATED"}
WEBHOOK_KINDS={"ROUTED","ASSIGNED","WORK_COMPLETED","PREDICTIVE_ALERT","DEADLINE_BREACHED","REOPENED"}

def now():return datetime.now(timezone.utc)
def uid():return str(uuid4())
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def timeline(g):return json.loads(g.timeline_json or "[]")
def cycle(g):return sum(x.get("stage")=="Reopened" for x in timeline(g))
def model_audit(db,g,kind,reason):
    db.add(AiAuditLog(log_code=uuid4().hex,grievance_code=g.source_id or str(g.id),agent="Action Engine",
        decision=json.dumps(dict(actor="AI_SYSTEM",model="policy-action-engine-v1",confidence=g.ai_confidence if kind=="ROUTED" else None,
            timestamp=now().isoformat(),reasoning=reason,action=kind)),human_approval="Policy-gated; no legal determination",actor="AI_SYSTEM"))

def current_policy(g,db):
    first=(timeline(g) or [{}])[0]
    gate=resolve_policy(db,first.get("category_id"),g.ward,g.ai_confidence,
        g.is_sensitive or detect_sensitive_grievance(g.description),check_prompt_injection(g.description))
    source=knowledge_source(db)
    manifest=db.get(DatasetManifest,1) if source else None
    p=gate.get("policy") or {}
    # Source, snapshot, current jurisdiction and exact routed department must agree.
    from app.services.live_policy import active, fingerprint
    current = active(db)
    expected = fingerprint(current) if current else manifest.fingerprint if manifest else None
    allowed=bool(source and manifest and first.get("policy_snapshot")==expected and
        first.get("policy_source")==source and not first.get("review") and not (first.get("policy_details") or {}).get("missing") and
        not gate["requires_human_review"] and not g.human_override and not g.is_sensitive and
        p.get("department")==g.department.name and g.priority!="Critical")
    return allowed,gate

def protected_now(db,g):
    if g.is_sensitive or g.citizen_name=="Identity protected" or detect_sensitive_grievance(g.description):
        return True
    first=(timeline(g) or [{}])[0]
    gate=resolve_policy(db,first.get("category_id"),g.ward,g.ai_confidence)
    return gate["sensitive"] or gate["identity_hiding"]

def _delivery(db,action,channel,destination,notification_id=None):
    item=ActionDelivery(id=uid(),delivery_key=digest(f"{action.id}:{channel}:{notification_id or destination}"),
        action_id=action.id,notification_id=notification_id,channel=channel,destination=destination,
        state="pending" if DEV or notification_relay.endpoint(channel) else "held",attempts=0,next_attempt_at=now())
    db.add(item)

def emit(db,g,kind,*,actor="HUMAN",dedupe=None,propagate=False):
    if kind not in MESSAGES:raise ValueError("Unknown event kind")
    db.flush()
    # Caller holds grievance row lock for persisted state changes. Database unique key is final guard.
    event_key=digest(f"{g.id}:{kind}:{dedupe if dedupe is not None else len(timeline(g))}")
    prior=db.scalar(select(CaseAction).where(CaseAction.event_key==event_key))
    if prior:return prior
    action=CaseAction(id=uid(),event_key=event_key,grievance_id=g.id,department_id=g.department_id,
        kind=kind,case_status=g.status,actor=actor)
    db.add(action)
    db.flush()
    # Citizen sees only their own case; assigned worker sees their own work-order events.
    recipients={g.citizen_id} if g.citizen_id else set()
    if g.assigned_worker_id and kind in {"ASSIGNED","PROOF_RETURNED","REOPENED","WORK_COMPLETED"}:
        recipients.add(g.assigned_worker_id)
    if kind=="REOPENED":
        from app.services.access import location_allowed
        for staff in db.scalars(select(User).where(User.is_active.is_(True),User.role.in_(["admin","officer"]))):
            if (staff.role=="admin" or staff.department_name==g.department.name) and location_allowed(staff,g):
                recipients.add(staff.id)
    for rid in recipients:
        u=db.get(User,rid)
        # Persist inbox even if disabled; it never becomes available to a disabled session.
        if not u:continue
        notice=CaseNotification(id=uid(),action_id=action.id,recipient_id=rid)
        db.add(notice);db.flush()
        if not protected_now(db,g) and u.role=="citizen" and rid==g.citizen_id:
            # Deliberately no actual phone/email in mock outbox.
            for channel in ("email","whatsapp"):
                if DEV:_delivery(db,action,channel,"mock_citizen_inbox",notice.id)
                elif (channel=="email" and u.notify_email and u.email and u.notification_email_verified==u.email) or (channel=="whatsapp" and u.notify_whatsapp and u.provider_subject and u.auth_provider=="supabase"):
                    _delivery(db,action,channel,"approved_relay",notice.id)
    if DEV and not protected_now(db,g) and kind in WEBHOOK_KINDS:
        route=db.scalar(select(CivicDepartment).where(CivicDepartment.department_name==g.department.name))
        # Directory values are synthetic IDs, not internet URLs.
        from app.services.live_policy import active, effective
        first = timeline(g)[0]
        rule = effective(active(db), first.get("category_id"), g.ward)
        hook = rule["webhook"] if rule and rule["department"] == g.department.name else route.mock_webhook_id if route else None
        if hook:
            _delivery(db, action, "webhook", hook)
    if not DEV and not protected_now(db,g) and kind in WEBHOOK_KINDS and current_policy(g,db)[0]:
        _delivery(db,action,"webhook","approved_relay")
    if actor=="AI_SYSTEM":model_audit(db,g,kind,MESSAGES[kind])
    if propagate and g.incident_id and not protected_now(db,g):
        # No mutation of sibling case status, owner, evidence or reference.
        members=db.scalars(select(Grievance).where(Grievance.incident_id==g.incident_id,
            Grievance.id!=g.id,Grievance.department_id==g.department_id,Grievance.is_sensitive.is_(False),
            Grievance.status!="Citizen Resolved").order_by(Grievance.id)).all()
        for member in members:
            if not protected_now(db,member):emit(db,member,"GROUP_UPDATE",actor="AI_SYSTEM",dedupe=action.id)
    return action

def escalate(db,g,reason):
    if reason not in {"PREDICTIVE_ALERT","DEADLINE_BREACHED","REOPENED","PRIORITY_REVIEW"}:
        raise ValueError("Unknown escalation")
    if g.status=="Citizen Resolved":return None
    if g.id is None:db.flush()
    attempt=cycle(g)
    previous=db.scalar(select(CaseEscalation).where(CaseEscalation.grievance_id==g.id,
        CaseEscalation.reason==reason,CaseEscalation.cycle==attempt))
    if previous:return previous
    action=emit(db,g,reason,actor="AI_SYSTEM",dedupe=f"escalation:{attempt}")
    row=CaseEscalation(id=uid(),grievance_id=g.id,action_id=action.id,reason=reason,cycle=attempt,state="open")
    db.add(row)
    return row

def filed(db,g,grouped=False):
    permitted,_=current_policy(g,db)
    action=emit(db,g,"ROUTED" if permitted else "REVIEW_QUEUED",actor="AI_SYSTEM",dedupe="filing",propagate=grouped)
    # Pre-breach escalation is independent from routing approval and never closes a case.
    first=(timeline(g) or [{}])[0]
    if permitted and (first.get("sla_forecast") or {}).get("escalation_recommended"):
        escalate(db,g,"PREDICTIVE_ALERT")
    if g.priority=="Critical" or g.is_sensitive:escalate(db,g,"PRIORITY_REVIEW")
    return action

def lifecycle(db,g,kind):
    if kind=="REOPENED":
        # The escalation itself is the notification; propagate separate aggregate update.
        row=escalate(db,g,"REOPENED")
        if row and g.incident_id and not protected_now(db,g):
            action=db.get(CaseAction,row.action_id)
            for member in db.scalars(select(Grievance).where(Grievance.incident_id==g.incident_id,
              Grievance.id!=g.id,Grievance.department_id==g.department_id,Grievance.is_sensitive.is_(False),Grievance.status!="Citizen Resolved")):
                if not protected_now(db,member):emit(db,member,"GROUP_UPDATE",actor="AI_SYSTEM",dedupe=action.id)
        return row
    action=emit(db,g,kind,actor="AI_SYSTEM" if kind in {"ROUTINE_FINALIZED","ROUTINE_VERIFIED"} else "HUMAN",
                propagate=kind in GROUP_KINDS)
    if kind in {"CITIZEN_RESOLVED","ROUTINE_FINALIZED"}:
        for row in db.scalars(select(CaseEscalation).where(CaseEscalation.grievance_id==g.id,CaseEscalation.state!="resolved")):
            row.state="resolved";row.resolved_at=now()
    return action

def _mock_tool(db,item,action):
    """Persist a mock receiver receipt. No network, PII, case references, or real contacts."""
    if not DEV:raise RuntimeError("Simulation disabled")
    existing=db.get(MockDeliveryReceipt,item.id)
    if existing:return existing
    receipt=MockDeliveryReceipt(delivery_id=item.id,channel=item.channel,destination=item.destination,
        payload={"event_id":action.id,"event":action.kind,"status":"simulated","schema_version":1})
    db.add(receipt)
    return receipt

def dispatch_pending(batch_size=100):
    """Bounded, retryable outbox. One commit contains mock receipt and delivery state.
    PostgreSQL skip-locked; preview SQLite obtains a write lock before selection.
    """
    from app.database import get_session_factory
    processed=simulated=failed=held=accepted=0
    with get_session_factory()() as db:
        if db.get_bind().dialect.name=="sqlite":db.execute(text("BEGIN IMMEDIATE"))
        stmt=select(ActionDelivery).where(ActionDelivery.state=="pending",ActionDelivery.next_attempt_at<=now()).order_by(ActionDelivery.created_at,ActionDelivery.id).limit(min(max(batch_size,1),100 if DEV else 15))
        if db.get_bind().dialect.name=="postgresql":stmt=stmt.with_for_update(skip_locked=True)
        for item in db.scalars(stmt).all():
            processed+=1
            action=db.get(CaseAction,item.action_id);g=db.get(Grievance,action.grievance_id)
            # Recheck sensitive/current department at delivery time, not just enqueue time.
            notification=db.get(CaseNotification,item.notification_id) if item.notification_id else None
            if not g or protected_now(db,g) or (item.channel=="webhook" and g.department_id!=action.department_id) or (
                notification and notification.recipient_id!=g.citizen_id):
                item.state="held";item.last_error="policy_hold";held+=1
                if g:model_audit(db,g,"DELIVERY_HELD","Outbox policy recheck prevented delivery.")
                continue
            if not DEV:
                u=db.get(User,notification.recipient_id) if notification else None
                recipient=None
                if item.channel=="email" and u and u.is_active and u.notify_email and u.email and u.notification_email_verified==u.email:recipient=u.email
                elif item.channel=="whatsapp" and u and u.is_active and u.notify_whatsapp and u.provider_subject and u.auth_provider=="supabase":recipient=u.phone
                if item.destination!="approved_relay" or not notification_relay.endpoint(item.channel) or (item.channel!="webhook" and not recipient) or (item.channel=="webhook" and not current_policy(g,db)[0]):
                    item.state="held";item.last_error="delivery_policy_hold";held+=1
                    continue
            item.attempts+=1
            try:
                # Nested transaction rolls back a partial adapter effect on failure.
                with db.begin_nested():
                    if DEV:_mock_tool(db,item,action)
                    else:
                        payload={"type":"status_notification","message":"Aapla Nanded: There is an update. Sign in to your portal to view it."}
                        if item.channel=="webhook":payload={"type":"department_event","event":action.kind,"department":g.department.name}
                        else:payload["recipient"]=recipient
                        notification_relay.send(item.channel,payload,item.delivery_key)
                item.state="simulated" if DEV else "accepted";item.completed_at=now();item.last_error=None
                if DEV:simulated+=1
                else:accepted+=1
                model_audit(db,g,"DELIVERY_SIMULATED" if DEV else "DELIVERY_ACCEPTED","Mock receipt; no external message sent." if DEV else "Approved relay accepted the message; delivery not yet confirmed.")
            except Exception:
                item.last_error="mock_adapter_failure" if DEV else "relay_failure"
                item.state="failed" if item.attempts>=5 else "pending"
                item.next_attempt_at=now()+timedelta(seconds=min(3600,2**item.attempts*15))
                failed+=1
                model_audit(db,g,"DELIVERY_RETRY","Delivery adapter failed; retry scheduled or attempts exhausted.")
        db.commit()
    return dict(processed=processed,simulated=simulated,failed=failed,held=held,**({} if DEV else {"accepted":accepted}))
