"""Shared six-stage analysis for draft and confirmed filing."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.agents.dataset import classify
from app.agents.forecast import unavailable
from app.agents.impact import impact_priority
from app.agents.incident import find_candidate, recurrence_signal
from app.agents.intake_agent import _heuristic_extract
from app.agents.language import detected_language
from app.agents.predictive_agent import compute_sla_risk_score
from app.agents.rag_agent import grounded_guidance
from app.config import DEV, E
from app.policies.safety import evaluate_policy, get_sla_hours, redact_pii
from app.models import Department
from app.services.civic_data import authoritative_match, knowledge_source, resolve_policy
from app.services.sovereign_ai import infer_draft

logger = logging.getLogger(__name__)
TRIAGE = "District Grievance Coordination Cell"


def run_grievance_agent_pipeline(
    db, raw_text, lat=None, lng=None, user_marked_sensitive=False, ward=None,
    allow_hosted_ai=False, reported_severity="unknown", affected_people_estimate=None, selected_category=None, policy_version=None, answers=None,
):
    from app.orchestration import engine

    from app.agents.language import women_harassment_hint
    user_marked_sensitive |= women_harassment_hint(raw_text) or any(
        women_harassment_hint(v) for v in (answers or {}).values() if isinstance(v,str))
    safe = redact_pii(raw_text)
    from app.services.agent_guard import allowed
    run_intake=allowed(db,"Intake","classify")
    proposal = classify(safe) if run_intake else None
    from app.services import linked_issues
    issues = linked_issues.detect(safe) if DEV and run_intake else {}
    if issues and (proposal or {}).get("category_id") not in issues and not (proposal or {}).get("sensitive"):
        from app.policies.safety import detect_sensitive_grievance
        if not detect_sensitive_grievance(safe) and not women_harassment_hint(safe):
            label = next(code for code in issues if code!="power")
            phrase = {"C004":"no water","C003":"water leak","C009":"streetlight broken",
                      "C001":"pothole","C008":"blocked drain","C006":"garbage not collected"}[label]
            proposal = classify(phrase)
    if not allowed(db,"Policy","evaluate") or not allowed(db,"Human gate","request confirmation"):
        raise PermissionError("Mandatory gates unavailable")
    match = authoritative_match(db, proposal)
    from app.services import live_policy as live
    from fastapi import HTTPException
    current = live.active(db)
    version = current["version"] if current else 1
    if policy_version is not None and policy_version != version:
        raise HTTPException(409, "Policy changed. Generate a new draft to review the current requirements.")
    selected_policy = current or (live.baseline(db) if DEV and selected_category else None)
    if selected_policy:
        safety_category = (match or {}).get("category_id") if (proposal or {}).get("confidence_basis") == "women_safety_phrase_proposal" else None
        cid = safety_category or selected_category or (match or {}).get("category_id")
        rule = live.effective(selected_policy, cid, ward)
        if selected_category and not live.effective(selected_policy, selected_category, ward):
            raise HTTPException(422, "Unknown policy category")
        if rule:
            user_marked_sensitive |= bool(match and (match["sensitive"] or match["identity_hiding"]))
            conflict = bool(selected_category and match and match["confidence"] >= .8 and match["category_id"] != selected_category)
            match = dict(rule, category=rule["subcategory"], priority=rule["default_priority"].title(),
                         confidence=0.0 if conflict else 1.0 if selected_category and not safety_category else match["confidence"],
                         rule_proposal=bool(selected_category or match.get("rule_proposal")))
            if selected_category and not safety_category:
                proposal = {"confidence_basis":"citizen_confirmed_category"}
    intake = _heuristic_extract(safe)
    triage = TRIAGE if DEV else E("TRIAGE_DEPARTMENT")
    accepted = match and (match["confidence"] >= .5 or match["rule_proposal"])
    if accepted:
        intake.update({field: match[field] for field in ("category", "department", "priority")})
        intake["title"] = match["category"] + " - reported"
    else:
        intake.update(department=triage, category="Awaiting human classification", priority="High")
    intake["priority"] = impact_priority(intake["priority"], reported_severity, affected_people_estimate)
    confidence = match["confidence"] if match else None
    category_id = match["category_id"] if accepted else None
    safety = evaluate_policy(raw_text, intake["department"], intake["priority"], user_marked_sensitive)
    if safety["injection_flagged"]:
        allowed(db,"Intake","grant access" if "admin" in safe.lower() else "execute instructions",source="report")
    gate = resolve_policy(db, category_id, ward, confidence, safety["is_sensitive"], safety["injection_flagged"])
    if intake["priority"] == "Critical":
        gate["requires_human_review"] = True
        gate["routine_candidate"] = False
        if "CRITICAL_PRIORITY" not in gate["reason_codes"]:
            gate["reason_codes"].append("CITIZEN_REPORTED_HAZARD")

    sla_hours = match["sla_hours"] if accepted else get_sla_hours(intake["department"], intake["priority"])
    advisory = {}
    duplicate = recurrence = None
    try:
        with db.begin_nested():
            advisory = engine.analyse(db, {
                "policy": gate, "taluka": ward, "category_id": category_id,
                "sla_hours": sla_hours,
            }, safe)
            if allowed(db,"GIS","compare",gate):
                duplicate = find_candidate(db, safe, intake["category"], intake["department"], ward, lat, lng)
                recurrence = recurrence_signal(db, safe, intake["category"], intake["department"], ward, lat, lng)
    except Exception:
        logger.warning("Grievance intelligence was unavailable", exc_info=False)
        advisory = {}
        duplicate = recurrence = None
        gate["requires_human_review"] = gate["sensitive"] = True
        gate["routine_candidate"] = False
        gate["reason_codes"].append("ANALYSIS_UNAVAILABLE")
    if not DEV and gate["requires_human_review"]:
        intake.update(department=triage, priority="Critical" if intake["priority"] == "Critical" else "High")
        department = db.scalar(select(Department).where(Department.name == triage))
        sla_hours = department.sla_hours if department else get_sla_hours(triage, intake["priority"])
        if intake["priority"] == "Critical":
            sla_hours = min(sla_hours, 24)

    cases = advisory.get("references", [])
    suggestion, model = infer_draft(
        safe, protected=gate["sensitive"] or safety["injection_flagged"],
        consent=allow_hosted_ai and confidence is not None and confidence >= .8,
        precedents=cases,
    ) if run_intake else (None,"intake_paused")
    rag = grounded_guidance(cases, (suggestion or {}).get("precedent_ids", []), gate["requires_human_review"])
    forecast = advisory.get("predictive") or unavailable("policy_gate")
    risk = compute_sla_risk_score(
        intake["priority"], "Submitted", datetime.now(timezone.utc) + timedelta(hours=sla_hours),
        2 if duplicate else 1,
    )
    trace = [
        ("Intake Agent", "Classified the complaint or sent it for triage"),
        ("Policy & Safety Agent", ", ".join(gate["reason_codes"]) or "Applied the current category policy"),
        ("Duplicate & GIS Agent", "Potential linked incident" if duplicate else "No eligible match"),
        ("Case Memory (RAG) Agent", f"{len(cases)} eligible cited precedents"),
        ("Predictive SLA Agent", "Historical cohort forecast available" if forecast["prediction_available"] else "Forecast unavailable"),
        ("Human Approval Gate", "Citizen confirmation required"),
    ]
    details = live.summary(gate["policy"], answers or {}) if current and gate["policy"] else None
    linked = [] if (gate["sensitive"] or gate["identity_hiding"] or safety["injection_flagged"]) else linked_issues.plan(db,current,issues,category_id,ward)
    if linked:
        intake["title"]=" · ".join(t["title"] for t in linked)[:300]
    return dict(
        linked_tasks=linked,
        policy_version=version, policy_details=details,
        model_assistance=suggestion, intake_engine=model, title=intake["title"], category_id=category_id,
        category=intake["category"], department=intake["department"], priority=intake["priority"],
        language=detected_language(raw_text), reported_duration=intake["reported_duration"], sla_hours=sla_hours,
        confidence=confidence, confidence_basis=(proposal or {}).get("confidence_basis", "unavailable"),
        needs_human_review=gate["requires_human_review"], policy_gate_reasons=gate["reason_codes"],
        is_sensitive=gate["sensitive"], injection_flagged=safety["injection_flagged"], sanitized_text=safe,
        missing_details=(
            (["Confirm district taluka"] if not gate["jurisdiction_match"] else [])
            + (["Select incident location"] if lat is None or lng is None else [])
            + (["Clarify affected people and severity"] if reported_severity == "unknown" or affected_people_estimate is None else [])
        ),
        policy_source=knowledge_source(db) if accepted else "UNCLASSIFIED",
        nearby_duplicate={k: duplicate[k] for k in ("distance_meters", "similarity", "window_hours")} if duplicate else None,
        similar_cases=cases, rag_guidance=rag, sla_forecast=forecast, sla_risk=risk, recurrence=recurrence,
        reason="Human review required." if gate["requires_human_review"] else "Routing and deadline follow the current policy.",
        agent_trace=[dict(agent=agent, status="awaiting_confirmation" if index == 5 else "completed", detail=detail)
                     for index, (agent, detail) in enumerate(trace)],
        _policy=gate, _analysis={k: v for k, v in advisory.items() if k != "references"},
    )
