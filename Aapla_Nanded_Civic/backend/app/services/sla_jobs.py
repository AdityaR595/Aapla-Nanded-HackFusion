"""Bounded, repeatable SLA refresh. Never changes workflow status or sends citizen data."""
import secrets, json
from app.agents.forecast import predict
from app.services.civic_data import resolve_policy,knowledge_source
from app.config import DEV
from datetime import datetime, timezone
from sqlalchemy import select
from app.database import get_session_factory
from app.models import Grievance, AiAuditLog
from app.agents.predictive_agent import compute_sla_risk_score
from app.services.action_engine import escalate

def refresh_sla(batch_size=200):
    cursor = 0
    updated = escalated = 0
    while True:
        with get_session_factory()() as db:
            rows = db.scalars(select(Grievance).where(Grievance.id > cursor, Grievance.status != 'Citizen Resolved').order_by(Grievance.id).limit(batch_size).with_for_update()).all()
            if not rows: break
            for g in rows:
                cursor = g.id
                score = compute_sla_risk_score(g.priority,g.status,g.sla_deadline,g.linked_count)['risk_score']
                from app.services import operations as ops
                from app.services.agent_guard import allowed
                deadline = g.sla_deadline
                breached = deadline is not None and (deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)) <= ops.clock(g)
                ops.tick(db,g,ops.clock(g))
                if knowledge_source(db) and not breached and not g.is_sensitive and deadline and g.created_at and not g.human_override:
                    timeline=json.loads(g.timeline_json or "[]")
                    first=timeline[0] if timeline else {}
                    cid=first.get("category_id")
                    if cid and allowed(db,"Forecast","estimate") and not first.get("review") and not resolve_policy(db,cid,g.ward,g.ai_confidence)["requires_human_review"]:
                        now=datetime.now(timezone.utc)
                        start=g.created_at if g.created_at.tzinfo else g.created_at.replace(tzinfo=timezone.utc)
                        end=deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)
                        forecast=predict(db,cid,g.ward,max(0,(now-start).total_seconds()/86400),(end-start).total_seconds()/86400)
                        if first.get("sla_forecast")!=forecast:
                            first["sla_forecast"]=forecast
                            g.timeline_json=json.dumps(timeline)
                        if forecast.get("escalation_recommended"):
                            score=max(score,80)
                            escalate(db,g,"PREDICTIVE_ALERT")
                            prior=db.scalar(select(AiAuditLog.id).where(AiAuditLog.grievance_code==g.source_id,
                                AiAuditLog.agent=="Predictive SLA Monitor").limit(1))
                            if prior is None and g.source_id:
                                db.add(AiAuditLog(log_code="LOG-"+secrets.token_hex(8),grievance_code=g.source_id,
                                    agent="Predictive SLA Monitor",actor="AI_SYSTEM",human_approval="Pending officer review",
                                    decision=json.dumps(dict(actor="AI_SYSTEM",model=forecast["model"],confidence=None,
                                        timestamp=now.isoformat(),reasoning="Pre-deadline historical risk above advisory threshold",
                                        breach_probability=forecast["breach_probability"],sample_size=forecast["sample_size"]))))
                                escalated+=1
                if breached:
                    escalate(db,g,"DEADLINE_BREACHED")
                    score = max(score,80)
                    prior = db.scalar(select(AiAuditLog.id).where(AiAuditLog.grievance_code==g.source_id,AiAuditLog.agent=='SLA Monitor',AiAuditLog.decision=='Deadline breached; human review required.').limit(1))
                    if prior is None and g.source_id:
                        db.add(AiAuditLog(log_code='LOG-'+secrets.token_hex(8),grievance_code=g.source_id,agent='SLA Monitor',decision='Deadline breached; human review required.',human_approval='Pending',actor='System'))
                        escalated += 1
                if (g.operations or {}).get("level"):score=max(80,score)
                if g.sla_risk_score != score:
                    g.sla_risk_score=score; updated += 1
            db.commit()
    return {'updated':updated,'escalated':escalated}
