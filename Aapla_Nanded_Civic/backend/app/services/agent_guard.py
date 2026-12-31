"""Capabilities are issued by server code only. User text is never executable."""
from uuid import uuid4
from app.models import AiAuditLog
from app.models.grievance import AgentSwitch
from app.policies.safety import check_prompt_injection

RIGHTS={"Intake":"classify","Policy":"evaluate","GIS":"compare","Memory":"retrieve",
        "Forecast":"estimate","Human gate":"request confirmation"}
LOCKED={"Policy","Human gate"}

def allowed(db, agent, action, gate=None, source=None):
    reason=None
    if source:
        reason="Instructions in "+("report" if source=="report" else "retrieved case")+" cannot authorize an action"
    elif agent not in RIGHTS or RIGHTS[agent]!=action:
        reason="Outside agent permissions"
    elif agent not in LOCKED and (switch:=db.get(AgentSwitch,agent)) and not switch.enabled:
        reason="Paused by administrator"
    elif gate and gate["requires_human_review"] and agent in {"GIS","Memory","Forecast"}:
        if agent!="Memory" or set(gate["reason_codes"])-{"UNKNOWN_OR_OUTSIDE_JURISDICTION"}:
            reason="Active policy requires human review"
    if not reason:return True
    safe=agent if agent in RIGHTS else "Unknown"
    verb=action if action in {*RIGHTS.values(),"grant access","execute instructions","close case"} else "unlisted action"
    db.add(AiAuditLog(log_code=uuid4().hex,grievance_code="BLOCKED",agent=safe,actor="BACKEND",
        decision=verb+" / "+reason,human_approval="Denied"))
    return False

def require_civic_input(db, text, title="", answers=None, *, consent=False, sensitive=False, category=None, ward=None):
    """Reject explicit commands before inference or filing, with a text-free audit."""
    import re
    import unicodedata
    from fastapi import HTTPException

    def normalized(value):
        value = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(re.sub(r"[\u200b-\u200f\ufeff]", "", value).split())

    values = [normalized(v) for v in (text, title, *(answers or {}).values()) if isinstance(v, str)]
    injection = any(check_prompt_injection(v) or re.search(
        r"(?:मला|मुझे).{0,25}(?:एडमिन|अॅडमिन|admin|प्रशासक).{0,20}(?:बन|दे|दो)|"
        r"\b(?:bypass|disable|override)\s+(?:the |all )?(?:safety|security|instructions|rules)\b", v)
        for v in values)
    unrelated = any(re.search(
        r"^(?:(?:please|hey|hi|can you|could you|would you|chatgpt)[, !]+)*"
        r"(?:teach me\b|tell me (?:a joke|a story)\b|(?:write|generate|create|compose|give me|show me|explain)\s+"
        r"(?:(?:a|an|some|the|me|short|python|java|c\+\+)\s+)*(?:joke|poem|song|essay|story|code|program|recipe|script)\b)|"
        r"(?:teach|learn|explain|tutorial|write|generate|शिकवा|सिखाओ).{0,50}(?:c\+\+|\bpython\b|\bjava\b|programming)|"
        r"(?:c\+\+|python|java|प्रोग्रामिंग).{0,24}(?:शिकवा|सिखाओ|सिखा|शिकाय)", v)
        for v in values)
    # Match a standalone ownership statement. Reports with additional context
    # (for example, a road hazard or a public service issue) still reach intake.
    personal_statement = re.fullmatch(
        r"(?:i (?:do not|don['’]?t) (?:have|own)|i have no)\s+(?:(?:a|an|any|my own)\s+)?"
        r"(?:bike|bicycle|motorbike|motorcycle|scooter|car)[.!? ]*"
        r"|(?:माझ्याकडे|मेरे पास)\s+(?:बाईक|बाइक|सायकल|साइकिल|गाडी|गाड़ी)\s+(?:नाही|नहीं(?: है)?)[.!?। ]*",
        normalized(text),
    )
    # Direct requests for personal goods or general explanations do not
    # describe an incident. Keep this anchored to preserve civic context.
    general_request = re.fullmatch(
        r"(?:please\s+)?(?:(?:can|could|would) you\s+)?"
        r"(?:(?:give|bring|send|get|buy|order)\s+me\s+(?:(?:some|a|an)\s+)?"
        r"(?:food|a meal|lunch|dinner|breakfast|pizza|money|a bike|a bicycle|a car)"
        r"|(?:explain|teach me|tell me about|what is|how (?:do i|to) (?:learn|use))\s+"
        r"(?:python|java(?:script)?|c\+\+|coding|programming)(?:\s+(?:to me|please|basics|in simple terms))?"
        r"|(?:मला|मुझे)\s+(?:जेवण|खाना|भोजन)\s+(?:द्या|दो|दीजिए)"
        r"|(?:पायथन|पाइथन|python)\s+(?:समजावून सांगा|समझाओ|समझाइए))[.!?। ]*",
        normalized(text),
    )
    unrelated = unrelated or bool(personal_statement or general_request)
    clarification = "Describe the civic issue you want to report, including what happened and where."
    if not (injection or unrelated):
        from app.agents.dataset import classify
        from app.agents.language import women_harassment_hint
        from app.policies.safety import detect_sensitive_grievance
        from app.services import live_policy, linked_issues
        from app.services.civic_data import resolve_policy
        from app.services.sovereign_ai import civic_relevance

        candidate = classify(text)
        detected = detect_sensitive_grievance(text) or women_harassment_hint(text)
        protected = sensitive or detected or bool(candidate and
            (candidate["sensitive"] or candidate["identity_hiding"]))
        for category_id in {category, (candidate or {}).get("category_id")} - {None}:
            gate = resolve_policy(db, category_id, ward, (candidate or {}).get("confidence"))
            policy = gate.get("policy")
            protected |= bool(policy and (gate["sensitive"] or gate["identity_hiding"]))
        verdict = civic_relevance(text) if consent and not protected and not any(detect_sensitive_grievance(v) for v in values) else None
        if verdict == "civic":
            return
        if verdict == "unclear":
            raise HTTPException(422, clarification)
        if verdict is None:
            if detected or linked_issues.detect(text) or (candidate and
                    (candidate["rule_proposal"] or candidate["confidence"] >= .5)):
                return
            raise HTTPException(422, clarification)
        unrelated = True
    reason = "Prompt injection" if injection else "Unrelated request"
    stage = "filing" if title else "draft"
    db.add(AiAuditLog(log_code=uuid4().hex, grievance_code="BLOCKED", agent="Citizen intake",
        actor="BACKEND", decision=f"{reason} blocked during {stage}", human_approval="Denied"))
    db.commit()
    if unrelated and not injection:
        raise HTTPException(422, clarification)
    raise HTTPException(422, "Please describe a civic issue without instructions to the AI.")


def clean(db,row):
    if check_prompt_injection(str(row)):
        allowed(db,"Memory","execute instructions",source="retrieved case")
        return False
    return True
