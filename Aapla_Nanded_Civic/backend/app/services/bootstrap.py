import json
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.config import BASE_DIR
from sqlalchemy.orm import Session

from app.policies.safety import DEPARTMENT_SLA_HOURS
from app.database import get_engine, get_session_factory
from app.models import AiAuditLog, Department, Grievance, User

def serialize_user(u: User) -> dict:
    return {
        "id": u.id,
        "user_code": u.user_code,
        "username": u.username,
        "name": u.full_name,
        "email": u.email or "",
        "phone": u.phone or "",
        "role": u.role,
        "department": u.department_name,
        "ward": u.ward,
        "jurisdiction":u.jurisdiction, "canReviewSensitive":u.can_review_sensitive, "isActive":u.is_active,
        "language": u.language,
        "authProvider": u.auth_provider,
        "digilockerVerified": bool(u.digilocker_verified),
    }


def serialize_grievance(g: Grievance, include_group: bool = False) -> dict:
    from app.policies.safety import redact_pii, mask_names
    from app.agents.language import women_harassment_hint
    safety_case = women_harassment_hint(g.description) or women_harassment_hint(g.title) or g.category == "Women safety / harassment concern"
    private = g.is_sensitive or safety_case

    def case_text(value):
        return mask_names(redact_pii(value), True) if safety_case and value else value

    timeline = json.loads(g.timeline_json) if g.timeline_json else []
    if safety_case:
        for event in timeline:
            if event.get("stage") == "Submitted":
                event["actor"] = "Citizen"
                event["model_assistance"] = None
            for key in ("note","verification_note","instructions"):
                if isinstance(event.get(key), str):
                    event[key] = mask_names(redact_pii(event[key]), True)
    dup_group = json.loads(g.duplicate_group_json) if g.duplicate_group_json else [g.source_id or f"NIV-{g.id}"]
    tasks = (g.operations or {}).get("tasks", [])
    return {
        "linkedWorkPending": sorted({t["department"] for t in tasks if t["status"] != "Done"})
            if not private and any(t["status"] == "Done" for t in tasks) else [],
        "db_id": g.id,
        "id": g.source_id or f"NIV-{1000 + g.id}",
        "incidentId": g.incident_id or f"INC-{200 + g.id}",
        "linkedDepartments": sorted({t["department"] for t in (g.operations or {}).get("tasks",[])}) if not private else [],
        "linkedCount": g.linked_count or 1,
        "title": "Women safety / harassment concern" if safety_case else redact_pii(g.title),
        "originalText": mask_names(redact_pii(g.description), safety_case),
        "language": g.language or "English",
        "category": g.category or "General Civic Issue",
        "department": g.department.name if g.department else "Unassigned",
        "priority": g.priority or "Medium",
        "status": g.status,
        "ward": g.ward or "Location not recorded",
        "address": g.address or g.ward or "Location not recorded",
        "lat": g.latitude,
        "lng": g.longitude,
        "citizenId": None if private else g.citizen_id,
        "citizenName": "Identity protected" if private else (g.citizen_name or "Name not recorded"),
        "assignedWorkerId": g.assigned_worker_id,
        "assignedWorkerName": g.assigned_worker_name,
        "workOrderId": g.work_order_id,
        "workOrderInstructions": case_text(g.work_order_instructions) or "",
        "createdAt": g.created_at.isoformat() if g.created_at else None,
        "slaDeadline": g.sla_deadline.isoformat() if g.sla_deadline else None,
        "slaRiskScore": g.sla_risk_score if g.sla_risk_score is not None else 35,
        "isSensitive": bool(private),
        "beforePhoto": f"/grievances/{g.id}/evidence/before" if g.before_photo else None,
        "afterPhoto": f"/grievances/{g.id}/evidence/after" if g.after_photo else None,
        "workerRemarks": case_text(g.worker_remarks) or "",
        "citizenFeedback": (
            {"rating": g.citizen_rating, "comment": case_text(g.citizen_feedback)}
            if g.citizen_rating is not None
            else None
        ),
        "aiMeta": {
            "confidence": g.ai_confidence if g.ai_confidence is not None else 0.0,
            "modelAssistance": timeline[0].get("model_assistance") if timeline and not private else None,
            "reportedImpact":timeline[0].get("reported_impact") if timeline else None,
            "confidenceBasis": timeline[0].get("confidence_basis") if timeline else None,
            "slaForecast": timeline[0].get("sla_forecast") if timeline and not private else None,
            "recurrence": timeline[0].get("recurrence") if timeline and not private else None,
            "ragGuidance": timeline[0].get("rag_guidance") if timeline and not private else None,
            "semanticEvidence": timeline[0].get("semantic_evidence", []) if timeline and not private else [],
            "reason": g.ai_reason or "Routing awaits verification.",
            "similarCases": g.similar_cases_count or 0,
            "duplicateGroup": dup_group if include_group else [g.source_id or f"NIV-{g.id}"],
            "humanOverride": bool(g.human_override),
            "categoryId": timeline[0].get("category_id") if timeline else None,
            "policySource": timeline[0].get("policy_source") if timeline else None,
            "policySnapshot": timeline[0].get("policy_snapshot") if timeline else None,
            "policyGateReasons": timeline[0].get("policy_gate_reasons", []) if timeline else [],
        },
        "timeline": timeline,
        "previousEvidence":[f"/grievances/{g.id}/evidence/previous-{i}" for i,_ in enumerate((g.operations or {}).get("archive",[]))],
        "evidenceChecks":(g.operations or {}).get("checks",[]),
        "escalationHistory":(g.operations or {}).get("events",[]),
        "needsHumanReview": safety_case or bool(timeline and timeline[0].get("review")),
        "document": timeline[0].get("document") if timeline else None,
    }


def init_and_seed_db() -> None:
    """Verify migrations and seed only the department list."""
    with get_engine().connect() as connection:
        actual = set(MigrationContext.configure(connection).get_current_heads())
    expected = set(ScriptDirectory(str(BASE_DIR / "alembic")).get_heads())
    if actual != expected:
        raise RuntimeError("Database schema is not current. Run python -m alembic upgrade head first.")
    with get_session_factory()() as db:
        if db.get_bind().dialect.name == "postgresql":
            from sqlalchemy import text
            db.execute(text("SELECT pg_advisory_xact_lock(7002)"))
        have = set(db.scalars(select(Department.name)))
        db.add_all(Department(name=n, sla_hours=h) for n, h in DEPARTMENT_SLA_HOURS.items() if n not in have)
        db.commit()
