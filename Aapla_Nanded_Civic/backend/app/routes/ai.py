from app.models.audit_log import audit_digest
from typing import Literal
import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select, case, func
from sqlalchemy.orm import Session, selectinload

from app.agents.orchestrator import run_grievance_agent_pipeline
from app.config import LOCAL_ASR_URL, DEV
from app import config
from app.services.sovereign_ai import transcribe_indian_audio
from app.database import get_db
from app.models import AiAuditLog, Department, Grievance
from app.schemas.grievance import AiIntakeRequest
from app.services.security import get_current_user, require_roles
from app.services.store import limiter

router = APIRouter(prefix="/api/v1/ai", tags=["AI Multi-Agent Pipeline & Analytics"])


@router.post("/intake", dependencies=[Depends(get_current_user), Depends(limiter("ai", 10))])
def ai_intake_extract(payload: AiIntakeRequest, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Runs the full 6-Agent workflow (Intake, Policy, Duplicate/GIS, RAG Case Memory, Predictive SLA, Human Gate)."""
    from app.services.agent_guard import require_civic_input
    require_civic_input(db, payload.text, answers=payload.answers, consent=payload.allow_hosted_ai,
                        sensitive=payload.is_sensitive, category=payload.category_id, ward=payload.ward)
    result = run_grievance_agent_pipeline(
        db=db,
        raw_text=payload.text, selected_category=payload.category_id, policy_version=payload.policy_version, answers=payload.answers,
        lat=payload.lat,
        lng=payload.lng,
        user_marked_sensitive=payload.is_sensitive,
        ward=payload.ward,
        allow_hosted_ai=payload.allow_hosted_ai,reported_severity=payload.reported_severity,affected_people_estimate=payload.affected_people_estimate,
    )
    result.pop("_policy")
    result.pop("_analysis")
    # Separate draft audit ID; no complaint, coordinates, name or case text in audit.
    from uuid import uuid4
    from datetime import datetime,timezone
    import json
    draft_id="DRAFT-"+uuid4().hex
    for step in result["agent_trace"]:
        db.add(AiAuditLog(log_code=uuid4().hex,grievance_code=draft_id,agent=step["agent"],
            actor="AI_SYSTEM",human_approval="Awaiting citizen confirmation",
            decision=json.dumps(dict(actor="AI_SYSTEM",model=result["intake_engine"] if step["agent"]=="Intake Agent" else "civic-intelligence-v2",confidence=result["confidence"],
                timestamp=datetime.now(timezone.utc).isoformat(),reasoning=step["detail"]))))
    from app.services.operations import processing
    processing(db,user,"Draft",result["intake_engine"])
    db.commit()
    if not DEV or result.get("is_sensitive"):
        for key in ("nearby_duplicate", "similar_cases", "rag_guidance", "agent_trace", "reason","sla_forecast","recurrence"):
            result.pop(key, None)
    return result


@router.post("/transcribe", dependencies=[Depends(get_current_user), Depends(limiter("stt", 5))])
async def transcribe_voice_audio(file: UploadFile = File(...), lang: Literal["mr", "hi", "en"] = "mr", consent:bool=False, user=Depends(get_current_user), db:Session=Depends(get_db)):
    """Speech-to-text on the district's own ASR server."""
    if config.ASR_PROVIDER=="disabled":
        raise HTTPException(503, "Voice transcription is not configured.")
    if config.ASR_PROVIDER=="sarvam" and not consent: raise HTTPException(403,"Consent required for hosted voice.")
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(413, "Audio must be under 5 MB.")
    if not content or not (file.content_type or "").split(";")[0] in ("audio/webm","video/webm","audio/mp4","video/mp4","audio/wav","audio/x-wav","audio/mpeg","audio/ogg","application/octet-stream"):
        raise HTTPException(422,"Unsupported audio file.")
    from uuid import uuid4
    from datetime import datetime,timezone
    import json
    def audit_voice(reason):
        from app.models.grievance import Receipt
        db.add(Receipt(owner=user.id,purpose="Voice to text / "+config.ASR_PROVIDER+" / "+reason))
        db.add(AiAuditLog(log_code=uuid4().hex,grievance_code="VOICE-"+uuid4().hex,agent="Voice intake",actor="AI_SYSTEM",
            human_approval="Citizen transcription request",decision=json.dumps(dict(actor="AI_SYSTEM",model="saaras:v4" if config.ASR_PROVIDER=="sarvam" else "district-local-asr",confidence=None,timestamp=datetime.now(timezone.utc).isoformat(),reasoning=reason))))
        db.commit()
    try:
        transcript=await transcribe_indian_audio(content, file.filename or "audio.webm", lang,consent=consent)
    except (httpx.HTTPError, KeyError, ValueError, RuntimeError, PermissionError):
        audit_voice("Transcription failed; typed intake available")
        raise HTTPException(502, "Transcription failed.")
    audit_voice("Transcription returned; citizen must confirm")
    return {"text":transcript,"provider":config.ASR_PROVIDER}


@router.get("/audit-logs")
def get_ai_audit_logs(user=Depends(require_roles("admin", "officer")), limit: int = 100, before_id: int | None = None, blocked_only: bool = False, highlights_only: bool = False, db: Session = Depends(get_db)):
    stmt = select(AiAuditLog)
    if user.role == "officer":
        stmt = stmt.join(Grievance, AiAuditLog.grievance_code == Grievance.source_id).join(Department, Grievance.department_id == Department.id).where(Department.name == user.department_name)
    from app.services.access import case_scope,scoped
    if scoped(user):
        if user.role=="admin" and not user.can_review_sensitive: stmt=stmt.join(Grievance,AiAuditLog.grievance_code==Grievance.source_id)
        if user.role=="officer" or not user.can_review_sensitive: stmt=case_scope(stmt,user)
    from datetime import timezone
    blocked = (AiAuditLog.grievance_code == "BLOCKED") & (AiAuditLog.agent == "Citizen intake")
    total, denied = db.execute(stmt.with_only_columns(
        func.count(AiAuditLog.id), func.count(case((blocked, 1))), maintain_column_froms=True
    )).one()
    if blocked_only:
        stmt = stmt.where(blocked)
    if highlights_only:
        from sqlalchemy import or_
        denied_action = (AiAuditLog.grievance_code == "BLOCKED") & or_(
            AiAuditLog.decision.contains("cannot authorize an action"),
            AiAuditLog.decision.contains("Outside agent permissions"),
        )
        stmt = stmt.where(or_(
            blocked, denied_action,
            AiAuditLog.agent.in_(["Duplicate & GIS Agent","Predictive SLA Monitor"]),
            AiAuditLog.decision.contains('"action": "PRIORITY_REVIEW"'),
        ))
    if before_id is not None:
        stmt = stmt.where(AiAuditLog.id < before_id)
    size = min(max(limit, 1), 200)
    logs = db.scalars(stmt.order_by(AiAuditLog.id.desc()).limit(size + 1)).all()
    more = len(logs) > size
    logs = logs[:size]
    return {
        "total": total, "blocked": denied, "next_before_id": logs[-1].id if more else None,
        "logs": [
            {
                "id": log.log_code,
                "entryHash": log.entry_hash, "previousHash": log.prev_hash,
                "integrity": bool(log.entry_hash) and log.entry_hash == audit_digest(log),
                "timestamp": (log.created_at if log.created_at.tzinfo else log.created_at.replace(tzinfo=timezone.utc)).isoformat() if log.created_at else "",
                "grievanceId": log.grievance_code,
                "agent": log.agent,
                "decision": log.decision,
                "humanApproval": log.human_approval,
                "actor": "Citizen" if log.agent in {"DPDP","Intake + Policy + Duplicate Agent","Stage 3 · Citizen Resolution Gate"} else log.actor,
            }
            for log in logs
        ]
    }


@router.get("/complaints-by-area")
def complaints_by_area(user=Depends(require_roles("admin")), db: Session=Depends(get_db)):
    from app.services.access import case_scope

    area = func.lower(func.trim(Grievance.ward))
    total = func.count(Grievance.id)
    stmt = select(func.min(func.trim(Grievance.ward)), Grievance.category, total).where(
        Grievance.is_sensitive.is_(False),
        Grievance.citizen_name != "Identity protected",
        func.trim(Grievance.ward) != "",
    )
    rows = db.execute(case_scope(stmt, user).group_by(area, Grievance.category)
                      .order_by(total.desc(), area, Grievance.category))
    return {"items":[{"area":ward,"issue":category,"count":count} for ward,category,count in rows]}


@router.get("/analytics")
def get_city_analytics(db: Session = Depends(get_db), user=Depends(require_roles("admin", "officer"))):
    closed = Grievance.status == "Citizen Resolved"
    risk = (Grievance.sla_risk_score >= 80) & (~closed)
    stmt = select(Department.name, func.count(Grievance.id),
                  func.sum(case((closed, 1), else_=0)), func.sum(case((risk, 1), else_=0))
                  ).outerjoin(Grievance, Grievance.department_id == Department.id).group_by(
                      Department.name).order_by(Department.name)
    if user.role == "officer":
        stmt = stmt.where(Department.name == user.department_name)
    from app.services.access import case_scope
    stmt=case_scope(stmt,user)
    total = resolved = high_risk = 0
    by_dept = []
    for name, count, done, urgent in db.execute(stmt):
        total += count
        resolved += done
        high_risk += urgent
        by_dept.append({"name": name.split()[0], "fullName": name,
                        "Open": count - done, "Resolved": done})
    return {"total": total, "resolved": resolved, "high_risk": high_risk,
            "verified_rate": round(resolved * 100 / total) if total else 0,
            "by_department": by_dept}

@router.get("/intelligence/status")
def intelligence_status(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    from app.agents.dataset import METRICS
    from app.agents.forecast import synthetic_backtest
    from app.models import HistoricalEmbedding
    from app.services.civic_data import knowledge_source
    source=knowledge_source(db)
    count=db.scalar(select(func.count()).select_from(HistoricalEmbedding)) if source else 0
    return {"classification":METRICS,"forecast_backtest":synthetic_backtest(),"indexed_safe_completed_cases":count,
        "memory_model":"civic-lsa64-v2","forecast_model":"kaplan-meier-conditional-v1",
        "data_source":source or "UNAVAILABLE_APPROVED_DATA_REQUIRED",
        "automatic_closure":False}

@router.get("/capabilities")
def capabilities(user=Depends(get_current_user)):
    from app.routes.gemini_live import enabled as gemini_live_enabled
    return {"gemini_live": user.role == "citizen" and gemini_live_enabled(),
            "llm":config.LLM_PROVIDER,"hosted_llm":config.LLM_PROVIDER in ("sarvam","openai_compatible") and config.ALLOW_HOSTED_LLM,
            "asr":config.ASR_PROVIDER,"hosted_voice":config.ASR_PROVIDER=="sarvam","voice_max_seconds":25}

@router.get("/workflow-traces")
def workflow_traces(user=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    from app.models import AgentRun
    # No complaint text or identifiers; only admin with sensitive access may review private operational traces.
    from app.services.access import scoped
    if scoped(user) and not user.can_review_sensitive:raise HTTPException(403,"Trace access restricted")
    rows=db.scalars(select(AgentRun).order_by(AgentRun.created_at.desc()).limit(50)).all()
    return {"traces":[{"status":r.state.get("status"),"url":r.state["langfuse_trace_url"]} for r in rows if r.state.get("langfuse_trace_url")]}
