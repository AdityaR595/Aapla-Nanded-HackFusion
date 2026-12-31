from fastapi.responses import Response
import hashlib, hmac
from app.config import JWT_SECRET_KEY
from sqlalchemy.exc import IntegrityError
from app.services import attachments
from app.routes.civic import documents
import json
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.agents.predictive_agent import compute_sla_risk_score
from app.agents.orchestrator import run_grievance_agent_pipeline
from app.services.civic_data import knowledge_source
from app.policies.safety import redact_pii, mask_names
from app.agents.language import women_harassment_hint
from app.database import get_db
from app.models import AiAuditLog, Department, Grievance, User, DatasetManifest
from app.policies.safety import ALLOWED_TRANSITIONS, DEPARTMENT_SLA_HOURS
from app.services.store import limiter
from app.config import DEV
from app.schemas.grievance import (
    CitizenConfirmRequest,
    RoutineResolutionRequest,
    GrievanceCreateRequest,
    OfficerOverrideRequest,
    OfficerVerifyRequest,
    WorkOrderAssignRequest,
    WorkerCompletionRequest,
)
from app.services.bootstrap import serialize_grievance
from app.services import action_engine
from app.services.security import get_current_user, require_roles

router = APIRouter(prefix="/api/v1/grievances", tags=["Grievances & 3-Stage Resolution"])


from app.services import operations as ops, photo_checks

def _now_label() -> str:
    return datetime.now(timezone.utc).strftime("%d %b, %I:%M %p")


def _append_timeline(g: Grievance, stage: str, actor: str, note: str) -> None:
    items = json.loads(g.timeline_json) if g.timeline_json else []
    items.append({"stage": stage, "timestamp": datetime.now(timezone.utc).isoformat(), "time": _now_label(), "actor": actor, "note": note})
    g.timeline_json = json.dumps(items)


def _log_audit(db: Session, gcode: str, agent: str, decision: str, approval: str, actor: str) -> None:
    db.add(
        AiAuditLog(
            log_code=f"LOG-{secrets.token_hex(8)}",
            grievance_code=gcode,
            agent=agent,
            decision=decision,
            human_approval=approval,
            actor=actor,
        )
    )


from app.services.access import case_scope, location_allowed, scoped

def _can_see(u: User, g: Grievance) -> bool:
    if not location_allowed(u,g): return False
    if u.role == "admin":
        return True
    if u.role == "officer":
        return bool(g.department and g.department.name == u.department_name)
    return u.id == (g.assigned_worker_id if u.role == "worker" else g.citizen_id)


def _guard(u: User, g: Grievance, new_status: str | None = None) -> None:
    if not _can_see(u, g):
        raise HTTPException(403, "Not your grievance.")
    if new_status and new_status not in ALLOWED_TRANSITIONS.get(g.status, set()):
        raise HTTPException(409, f"Cannot move from {g.status} to {new_status}.")


def _find_grievance(db: Session, grievance_ref: str) -> Grievance:
    stmt = select(Grievance).options(selectinload(Grievance.department)).with_for_update(of=Grievance)
    if grievance_ref.isdigit():
        g = db.scalar(stmt.where(Grievance.id == int(grievance_ref)))
    else:
        g = db.scalar(stmt.where(Grievance.source_id == grievance_ref.upper()))
    if not g:
        raise HTTPException(status_code=404, detail=f"Grievance '{grievance_ref}' not found.")
    return g


def _worker_order(g):
    # Field crews need site details, not the citizen profile or private history.
    record = serialize_grievance(g)
    order = {k:record[k] for k in (
        "id","title","department","category","status","priority","assignedWorkerId",
        "workOrderId","createdAt","slaDeadline","isSensitive","linkedCount")}
    order["workOrderInstructions"] = redact_pii(record["workOrderInstructions"])
    order["aiMeta"] = {"duplicateGroup":[record["id"]]}
    if not record["isSensitive"]:
        for key in ("address","ward","lat","lng","beforePhoto","afterPhoto"):
            order[key] = record[key]
        order["originalText"] = redact_pii(record["originalText"] or "")
        landmark = (g.policy_answers or {}).get("landmark")
        if isinstance(landmark, str):
            order["landmark"] = redact_pii(landmark)
    else:
        order["title"] = order["category"]
    if g.status == "In Progress":
        for event in reversed(record["timeline"]):
            if event.get("stage") == "Assigned":
                break
            if event.get("stage") == "Returned to Worker":
                order["reworkNote"] = redact_pii(event.get("note") or "")
                break
    return order


@router.get("")
def list_grievances(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0,le=100000),
    before_id: int | None = Query(default=None,ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Grievance).options(selectinload(Grievance.department)).order_by(Grievance.id.desc())
    if user.role == "citizen":
        stmt = stmt.where(Grievance.citizen_id == user.id)
    elif user.role == "worker":
        stmt = stmt.where(Grievance.assigned_worker_id == user.id)
    elif user.role == "officer":
        stmt = stmt.join(Grievance.department).where(Department.name == user.department_name)
    stmt=case_scope(stmt,user)
    if status_filter:
        stmt = stmt.where(Grievance.status == status_filter)
    if before_id is not None:stmt=stmt.where(Grievance.id<before_id)
    rows = db.scalars(stmt.offset(offset if before_id is None else 0).limit(limit+1)).all()
    more=len(rows)>limit;rows=rows[:limit]
    items = [_worker_order(r) if user.role == "worker" else serialize_grievance(r, include_group=user.role in ("admin","officer") and not scoped(user)) for r in rows]
    if user.role == "officer":
        for item, case in zip(items, rows):
            item["policyAnswers"] = {k: redact_pii(v) if isinstance(v,str) else v
                                     for k,v in (case.policy_answers or {}).items()} if not item["isSensitive"] else {}
    if user.role in ("citizen", "worker"):
        for item in items: item["aiMeta"]["duplicateGroup"] = [item["id"]]
    return {"items": items, "count": len(rows), "next_before_id":rows[-1].id if more and rows else None}


@router.get("/track/{tracking_code}", dependencies=[Depends(limiter("track", 30))])
def track_grievance(tracking_code: str, db: Session = Depends(get_db)):
    """Public: status only, no names, text, photos or location."""
    g = db.scalar(select(Grievance).where(Grievance.source_id == tracking_code.upper()))
    if not g or g.is_sensitive or women_harassment_hint(g.description):
        raise HTTPException(404, "Grievance not found.")
    return {"id": g.source_id, "status": g.status, "priority": g.priority, "slaDeadline": g.sla_deadline}


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(limiter("create", 10, 600))])
def create_grievance(
    payload: GrievanceCreateRequest,
    user: User = Depends(require_roles("citizen")),
    db: Session = Depends(get_db),
):
    from app.config import APPROVED_JURISDICTIONS
    if not DEV and payload.ward not in APPROVED_JURISDICTIONS:raise HTTPException(422,"Select an approved district locality.")
    if (payload.lat is None)!=(payload.lng is None):raise HTTPException(422,"Supply both coordinates or neither.")
    # A retry of the same submission gets its original receipt even after a lost response.
    from app.config import PREVIEW
    idem = payload.submission_key
    keyed_id = None
    if idem:
        keyed_id = "NIV-" + hmac.new(b"local-preview-receipt" if PREVIEW else JWT_SECRET_KEY.encode(),f"filing:{user.id}:{idem}".encode(),
                                    hashlib.sha256).hexdigest()[:32].upper()
        previous = db.scalar(select(Grievance).where(Grievance.source_id==keyed_id,Grievance.citizen_id==user.id))
        if previous:
            return serialize_grievance(previous)
    from app.services.agent_guard import require_civic_input
    safety_case = women_harassment_hint(payload.original_text) or women_harassment_hint(payload.title)
    require_civic_input(db, payload.original_text, payload.title, payload.answers, consent=payload.allow_hosted_ai,
                        sensitive=payload.is_sensitive or safety_case, category=payload.category_id, ward=payload.ward)
    document = None
    if payload.document_id:
        document = next((d for d in documents(user)["documents"] if d["id"] == payload.document_id), None)
        if not document:
            raise HTTPException(422, "Unverified document")
    from app.services import live_policy as live
    if DEV:
        live.lock(db)
    advice = run_grievance_agent_pipeline(
        db, payload.original_text, selected_category=payload.category_id, policy_version=payload.policy_version, answers=payload.answers, lat=payload.lat, lng=payload.lng, ward=payload.ward,
        user_marked_sensitive=payload.is_sensitive or safety_case, allow_hosted_ai=payload.allow_hosted_ai,
        reported_severity=payload.reported_severity, affected_people_estimate=payload.affected_people_estimate,
    )
    gate = advice["_policy"]
    dept = db.scalar(select(Department).where(Department.name == advice["department"]))
    if not dept:
        if not DEV:
            raise HTTPException(503, "Department not provisioned")
        dept = Department(name=advice["department"], sla_hours=advice["sla_hours"])
        db.add(dept)
        db.flush()
    manifest = db.get(DatasetManifest, 1) if gate["policy"] else None
    hide = gate["identity_hiding"] or advice["is_sensitive"]
    source_id = keyed_id or f"NIV-{secrets.token_hex(12).upper()}"
    incident_id = f"INC-{secrets.token_hex(6).upper()}"
    sla_deadline = datetime.now(timezone.utc) + timedelta(hours=advice["sla_hours"])
    risk = compute_sla_risk_score(advice["priority"], "Submitted", sla_deadline, 1)

    current = live.active(db)
    answers = {f["field_id"]:payload.answers[f["field_id"]] for f in (gate["policy"] or {}).get("fields", [])
               if live.valid(f, payload.answers.get(f["field_id"]))}
    g = Grievance(
        policy_answers=answers,        source_id=source_id,
        incident_id=incident_id,
        linked_count=1,
        title=advice["title"] if safety_case else redact_pii(payload.title.strip()),
        description=mask_names(advice["sanitized_text"], safety_case),
        language=advice["language"],
        category=advice["category"],
        department=dept,
        priority=advice["priority"],
        status="Submitted",
        ward=payload.ward,
        address=redact_pii(payload.address),
        latitude=payload.lat,
        longitude=payload.lng,
        citizen_id=user.id,
        citizen_name="Identity protected" if hide else user.full_name,
        before_photo=attachments.save(payload.before_photo),
        sla_deadline=sla_deadline,
        sla_risk_score=risk["risk_score"],
        is_sensitive=advice["is_sensitive"],
        ai_confidence=advice["confidence"] or 0.0,
        ai_reason=advice["reason"],
        similar_cases_count=len(advice["similar_cases"]),
        duplicate_group_json=json.dumps([source_id]),
        timeline_json=json.dumps([
            {
                "stage": "Submitted",
                "reported_impact":{"severity":payload.reported_severity,"affected_people_estimate":payload.affected_people_estimate,"verified":False},
                "document": document,
                "category_id": advice["category_id"],
                "policy_source": advice["policy_source"],
                "policy_gate_reasons": advice["policy_gate_reasons"],
                "policy_details": advice["policy_details"],
                "policy_snapshot": live.fingerprint(current) if current else manifest.fingerprint if manifest else None,
                "review": advice["needs_human_review"],
                "time": _now_label(),
                "actor": "Citizen" if hide else f"{user.full_name} (Citizen)",
                "note": f"Confirmed AI draft ({advice['language']})",
            }
        ]),
    )
    from app.services.agent_guard import allowed
    with db.no_autoflush:
        gis_enabled=allowed(db,"GIS","compare") if not gate["requires_human_review"] else False
    ops.initialize(db,g,payload.before_photo,advice,user)
    from app.orchestration.engine import confirmed_filing
    from app.orchestration.tracing import export
    workflow = confirmed_filing(db, user.id, advice, source_id)
    timeline = json.loads(g.timeline_json)
    model = advice["intake_engine"]
    timeline[0].update(
        workflow_id=workflow.id, intake_engine=model, model_assistance=advice["model_assistance"],
        sla_forecast=advice["sla_forecast"], semantic_evidence=workflow.state["evidence"],
        rag_guidance=advice["rag_guidance"], confidence_basis=advice["confidence_basis"],
        recurrence=advice["recurrence"],
    )
    if advice["sla_forecast"]["escalation_recommended"]:
        g.sla_risk_score = max(g.sla_risk_score, 80)
    g.timeline_json = json.dumps(timeline)
    # Link only confidently classified, non-sensitive, recent, genuinely nearby reports.
    # All reports retain independent lifecycle, owner, receipt and resolution authority.
    grouped=False
    if knowledge_source(db) and gate and not gate["requires_human_review"] and gis_enabled and not g.is_sensitive and workflow.state["status"] == "advisory_complete":
        from app.agents.incident import find_candidate
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(7003)"))
        with db.no_autoflush:
            found = find_candidate(db,g.description,g.category,dept.name,g.ward,g.latitude,g.longitude)
        candidate=found["candidate"] if found else None
        if candidate:
            grouped=True
            # Record linking evidence without exposing other citizen IDs in a draft.
            timeline[0]["incident_match"]={k:v for k,v in found.items() if k!="candidate"}
            g.timeline_json=json.dumps(timeline)
            with db.no_autoflush:
                group = db.scalars(select(Grievance).where(Grievance.incident_id == candidate.incident_id,
                            Grievance.is_sensitive.is_(False),Grievance.department_id == dept.id)).all()
            g.incident_id=candidate.incident_id
            incident_id=g.incident_id
            ids=[c.source_id for c in group]+[source_id]
            for c in [*group,g]:
                c.linked_count=len(ids);c.duplicate_group_json=json.dumps(ids)
                index=compute_sla_risk_score(c.priority,c.status,c.sla_deadline,len(ids))["risk_score"]
                case_timeline=json.loads(c.timeline_json or "[]")
                if case_timeline and (case_timeline[0].get("sla_forecast") or {}).get("escalation_recommended"):
                    index=max(index,80)
                c.sla_risk_score=0 if c.status=="Citizen Resolved" else index
            # External consumers see the aggregate count, not another citizen's receipt.
            _log_audit(db,source_id,"Incident Intelligence",json.dumps({"actor":"AI_SYSTEM","model":found["model"],
                "confidence":None,"timestamp":datetime.now(timezone.utc).isoformat(),"reasoning":"Same category and area, semantic and lexical support, within 150m and 72h; independent lifecycle retained.","similarity":found["similarity"],"distance_meters":found["distance_meters"]}),"Advisory grouping","AI_SYSTEM")
    db.add(g)
    _log_audit(db, source_id, "DPDP", json.dumps({"purpose":"filing", "language":payload.language, "version":payload.consent_version}), "Accepted", user.user_code)
    _log_audit(
        db,
        source_id,
        "Intake + Policy + Duplicate Agent",
        f"Classified {g.priority} · {dept.name} (Incident {incident_id}, Risk {risk['risk_score']}%)",
        "Confirmed by Citizen",
        "Citizen",
    )
    try:
        db.flush()
        action=action_engine.filed(db,g,grouped)
        # Action result and filing checkpoint are committed atomically, even on timeout retry.
        workflow.state={**workflow.state,"applied_action":{"kind":action.kind,"event_id":action.id,"state":"committed"}}
        db.commit()
    except IntegrityError:
        db.rollback()
        if keyed_id:
            previous = db.scalar(select(Grievance).where(Grievance.source_id==keyed_id,Grievance.citizen_id==user.id))
            if previous:
                return serialize_grievance(previous)
        raise
    db.refresh(g)
    trace_url=export(workflow.state)
    if trace_url:
        try:
            workflow.state={**workflow.state,"langfuse_trace_url":trace_url};db.commit()
        except Exception:db.rollback()
    result=serialize_grievance(g)
    result["aiMeta"]["duplicateGroup"]=[result["id"]]
    return result


@router.post("/{grievance_ref}/override")
def override_ai_routing(
    grievance_ref: str,
    payload: OfficerOverrideRequest,
    officer: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    g = _find_grievance(db, grievance_ref)
    _guard(officer, g, None)
    dept = db.scalar(select(Department).where(Department.name == payload.department))
    if not dept:
        raise HTTPException(422, "Unknown department")

    if g.status not in {"Submitted", "Reopened"}:
        raise HTTPException(409, "Routing can only change before assignment or after reopening.")
    g.assigned_worker_id = None
    g.assigned_worker_name = None
    if g.department.name!=dept.name:
        state=g.operations or {}
        g.operations={**state,"former":state.get("former",[])+[g.department.name]}
    g.department = dept
    g.priority = payload.priority
    g.human_override = True
    risk = compute_sla_risk_score(g.priority, g.status, g.sla_deadline, g.linked_count)
    g.sla_risk_score = risk["risk_score"]
    _append_timeline(g, "Reviewed", f"{officer.full_name} (Officer)", f"AI Override → {dept.name} / {payload.priority}. {payload.reason}")
    _log_audit(db, g.source_id or str(g.id), "Human-in-the-Loop Override", f"Changed routing to {dept.name} ({payload.priority})", "Overridden by Officer", officer.full_name)
    action_engine.lifecycle(db,g,"ROUTING_UPDATED")
    db.commit()
    db.refresh(g)
    return serialize_grievance(g)


@router.post("/{grievance_ref}/assign")
def assign_work_order(
    grievance_ref: str,
    payload: WorkOrderAssignRequest,
    officer: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    g = _find_grievance(db, grievance_ref)
    _guard(officer, g, "Assigned")
    worker = db.scalar(select(User).where(User.id == payload.worker_id, User.role == "worker", User.is_active.is_(True)))
    if not worker or worker.department_name != g.department.name or not location_allowed(worker,g):
        raise HTTPException(status_code=404, detail="Field worker not found.")

    wo_id = f"WO-{secrets.token_hex(4).upper()}"
    g.status = "Assigned"
    g.assigned_worker_id = worker.id
    g.assigned_worker_name = worker.full_name
    g.work_order_id = wo_id
    if len(payload.instructions.strip())<3:raise HTTPException(422,"Enter work instructions.")
    g.work_order_instructions = redact_pii(payload.instructions.strip())
    _append_timeline(g, "Assigned", f"{officer.full_name} (Officer)", f"Issued {wo_id} to {worker.full_name}: {g.work_order_instructions}")
    _log_audit(db, g.source_id or str(g.id), "Action Agent (Work Order)", f"Dispatched {wo_id} to {worker.full_name}", "Authorized by Officer", officer.full_name)
    action_engine.lifecycle(db,g,"ASSIGNED")
    db.commit()
    db.refresh(g)
    return serialize_grievance(g)


@router.post("/{grievance_ref}/start")
def start_work_order(
    grievance_ref: str,
    worker: User = Depends(require_roles("worker")),
    db: Session = Depends(get_db),
):
    g = _find_grievance(db, grievance_ref)
    _guard(worker, g, "In Progress")
    g.status = "In Progress"
    _append_timeline(g, "In Progress", f"{worker.full_name} (Field Worker)", "Accepted assignment and arrived on site.")
    action_engine.lifecycle(db,g,"WORK_STARTED")
    db.commit()
    db.refresh(g)
    return _worker_order(g)


@router.post("/{grievance_ref}/complete")
def submit_work_completion(
    grievance_ref: str,
    payload: WorkerCompletionRequest,
    worker: User = Depends(require_roles("worker")),
    db: Session = Depends(get_db),
):
    """Stage 1 of 3-Stage Closure: Worker submits proof photo only (cannot close citizen ticket)."""
    g = _find_grievance(db, grievance_ref)
    _guard(worker, g, "Work Completed")
    g.status = "Work Completed"
    photo_checks.upload(db,g,payload.after_photo)
    g.worker_remarks = payload.remarks
    _append_timeline(g, "Work Completed", f"{worker.full_name} (Field Worker)", f"Uploaded after-repair proof. {payload.remarks}")
    _log_audit(db, g.source_id or str(g.id), "Stage 1 · Field Proof Submission", "After-repair photo uploaded; queued for Officer Verification", "Awaiting Officer Approval", worker.full_name)
    action_engine.lifecycle(db,g,"WORK_COMPLETED")
    db.commit()
    db.refresh(g)
    return _worker_order(g)


def check_evidence(g, after, note, *, manual=False):
    ops.require_done(g)
    details = action_engine.timeline(g)[0].get("policy_details") or {}
    if details.get("evidence") == "before_after":
        if not after:
            raise HTTPException(422, "An after photo is required.")
        if not g.before_photo and not manual:
            raise HTTPException(422, "The missing before photo requires manual officer review.")
    if details.get("evidence") == "officer_note" and not (note or "").strip():
        raise HTTPException(422, "This policy requires a work note.")


@router.post("/{grievance_ref}/verify")
def verify_work_proof(
    grievance_ref: str,
    payload: OfficerVerifyRequest,
    officer: User = Depends(require_roles("officer", "admin")),
    db: Session = Depends(get_db),
):
    """Stage 2 of 3-Stage Closure: Officer accepts evidence or sends back to worker."""
    g = _find_grievance(db, grievance_ref)
    _guard(officer, g, "Officer Verified" if payload.approved else "In Progress")
    manual = bool(payload.approved and not g.before_photo and g.after_photo)
    if manual and not payload.note.strip():
        raise HTTPException(422, "Enter officer remarks after reviewing the after photo.")
    if payload.approved:
        check_evidence(g, g.after_photo, payload.note or g.worker_remarks, manual=manual)
    if payload.approved:ops.awaiting(g)
    g.status = "Officer Verified" if payload.approved else "In Progress"
    _append_timeline(
        g,
        "Officer Verified" if payload.approved else "Returned to Worker",
        f"{officer.full_name} (Officer)",
        ("Manual review of after photo (no before photo). " + redact_pii(payload.note.strip())) if manual else
        payload.note or ("Evidence verified; sent to citizen for final sign-off." if payload.approved else "Evidence rejected; rework required."),
    )
    if manual:
        records=action_engine.timeline(g)
        records[-1]["manual_after_review"]=True
        g.timeline_json=json.dumps(records)
        g.operations={**(g.operations or {}),"manual_review":{"photo":g.after_photo,"order":g.work_order_id,
                      "cycle":action_engine.cycle(g),"officer":officer.id,"at":records[-1]["timestamp"]}}
    _log_audit(
        db,
        g.source_id or str(g.id),
        "Stage 2 · Officer Verification Gate",
        "Officer manually verified after photo without before photo" if manual else "Officer verified repair proof" if payload.approved else "Officer rejected proof and returned to worker",
        "Approved by Officer" if payload.approved else "Rejected by Officer",
        officer.full_name,
    )
    action_engine.lifecycle(db,g,"PROOF_VERIFIED" if payload.approved else "PROOF_RETURNED")
    db.commit()
    db.refresh(g)
    return serialize_grievance(g)


@router.post("/{grievance_ref}/inspect-proof")
def inspect_proof(grievance_ref:str,payload:RoutineResolutionRequest,
    officer:User=Depends(require_roles("officer","admin")),db:Session=Depends(get_db)):
    g=_find_grievance(db,grievance_ref)
    _guard(officer,g)
    after_bytes = attachments.normalize(payload.after_photo)
    original=g.operations
    with db.no_autoflush:
        g.operations={**(original or {}),"after":photo_checks.describe(payload.after_photo,g)}
        photo_checks.assess(db,g,after_bytes=after_bytes)
        checks=g.operations["checks"]
        g.operations=original
    return {"checks":checks}

@router.post("/{grievance_ref}/routine-verify")
def verify_routine_resolution(grievance_ref:str,payload:RoutineResolutionRequest,
    officer:User=Depends(require_roles("officer","admin")),db:Session=Depends(get_db)):
    """Already resolved in the real world: authorize existing proof, not a generated fix.
    A citizen must still explicitly consent. Never available for protected/uncertain cases.
    """
    g=_find_grievance(db,grievance_ref)
    _guard(officer,g)
    if g.status!="Submitted" or g.assigned_worker_id or g.work_order_id:
        raise HTTPException(409,"Routine shortcut only applies to an unassigned submitted case.")
    if not action_engine.current_policy(g,db)[0]:
        raise HTTPException(409,"Policy requires the normal human-reviewed process.")
    check_evidence(g, payload.after_photo, payload.note)
    photo_checks.upload(db,g,payload.after_photo)
    ops.awaiting(g)
    g.worker_remarks=payload.note
    g.status="Officer Verified"
    _append_timeline(g,"Officer Verified",f"{officer.full_name} (Officer)","Officer attested existing resolution and reviewed uploaded evidence. Citizen confirmation required.")
    records=action_engine.timeline(g)
    records[-1]["routine_verified"]=True
    records[-1]["verification_note"]=redact_pii(payload.note)
    g.timeline_json=json.dumps(records)
    _log_audit(db,g.source_id or str(g.id),"Routine Evidence Verification",
        "Authorized officer verified existing resolution evidence; no automated claim of completed repair","Officer attestation",officer.full_name)
    action_engine.lifecycle(db,g,"ROUTINE_VERIFIED")
    db.commit();db.refresh(g)
    return serialize_grievance(g)


@router.post("/{grievance_ref}/citizen-confirm")
def citizen_confirm_resolution(
    grievance_ref: str,
    payload: CitizenConfirmRequest,
    citizen: User = Depends(require_roles("citizen")),
    db: Session = Depends(get_db),
):
    """Stage 3 of 3-Stage Closure: Citizen confirms resolution or reopens complaint."""
    g = _find_grievance(db, grievance_ref)
    _guard(citizen, g, "Citizen Resolved" if payload.resolved else "Reopened")
    if payload.resolved:
        details = action_engine.timeline(g)[0].get("policy_details") or {}
        if details.get("missing"):
            raise HTTPException(422, "Please complete the pending policy questions before confirmation.")
        review=(g.operations or {}).get("manual_review") or {}
        manual=bool(review.get("officer") and g.after_photo and review.get("photo")==g.after_photo
                    and review.get("order")==g.work_order_id and review.get("cycle")==action_engine.cycle(g))
        check_evidence(g, g.after_photo, g.worker_remarks or action_engine.timeline(g)[-1].get("note"), manual=manual)
    prior_timeline=action_engine.timeline(g)
    routine=bool(payload.resolved and prior_timeline and prior_timeline[-1].get("routine_verified") and g.after_photo
                 and action_engine.current_policy(g,db)[0])
    g.status = "Citizen Resolved" if payload.resolved else "Reopened"
    g.sla_risk_score = 0 if payload.resolved else 90
    g.citizen_rating = payload.rating
    g.citizen_feedback = payload.comment
    _append_timeline(
        g,
        g.status,
        f"{g.citizen_name} (Citizen)",
        f"Confirmed resolved ({payload.rating}/5). {payload.comment}" if payload.resolved else f"Disputed and reopened: {payload.comment}",
    )
    _log_audit(
        db,
        g.source_id or str(g.id),
        "Stage 3 · Citizen Resolution Gate",
        f"Citizen closed ticket ({payload.rating}/5)" if payload.resolved else "Citizen disputed proof and reopened complaint",
        "Closed by Citizen" if payload.resolved else "Reopened by Citizen",
        g.citizen_name,
    )
    g.operations={**(g.operations or {}),"urgent":False,"reply_due":None}
    if not payload.resolved:
        from copy import deepcopy
        state=deepcopy(g.operations)
        if state.get("tasks"):
            for task in state["tasks"]:
                if task["status"]=="Done":
                    task["status"]="Ready"
                    for key in ("worker_id","worker_name","instructions","work_status","worker_remarks","after_photo"):
                        task.pop(key,None)
                    task["history"].append(dict(at=ops.clock(g).isoformat(),origin=task["department"],target=task["department"],action="Reopened"))
            ops.refresh(state["tasks"])
            state["version"]=state.get("version",0)+1
            g.operations=state
        ops.advance(db,g,"Citizen dispute",ops.clock(g))
    action_engine.lifecycle(db,g,"ROUTINE_FINALIZED" if routine else "CITIZEN_RESOLVED" if payload.resolved else "REOPENED")
    db.commit()
    db.refresh(g)
    return serialize_grievance(g)


@router.get("/{grievance_ref}/evidence/{kind}")
def get_evidence(grievance_ref: str, kind: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = _find_grievance(db, grievance_ref)
    if kind.startswith("linked-"):
        task = next((t for t in (g.operations or {}).get("tasks",[]) if str(t["id"])==kind[7:]),None)
        permitted = task and location_allowed(user,g) and not g.is_sensitive and g.citizen_name!="Identity protected" and (
            user.role=="admin" or user.role=="officer" and user.department_name==task["department"]
            or user.role=="worker" and task.get("worker_id")==user.id and user.department_name==task["department"])
        if not permitted:
            raise HTTPException(404,"Evidence not found")
        value=task.get("after_photo")
    else:
        _guard(user, g)
    if kind.startswith("linked-"):
        pass
    elif kind in {"before","after"}:
        value = g.before_photo if kind == "before" else g.after_photo
    elif kind.startswith("previous-") and user.role!="worker" and kind[9:].isdigit() and len(kind)<16:
        archive=(g.operations or {}).get("archive",[])
        index=int(kind[9:])
        value=archive[index]["key"] if index<len(archive) else None
    else:raise HTTPException(404,"Evidence not found")
    data=attachments.read(value)
    if g.citizen_id and user.role!="citizen":
        from app.models.grievance import Receipt
        db.add(Receipt(owner=g.citizen_id,purpose=f"{g.source_id} / {kind} evidence supplied to {user.role} for review"))
        db.commit()
    return Response(data, media_type="image/jpeg", headers={"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff"})
