import re

DEPARTMENT_SLA_HOURS = {
    "Sanitation & Solid Waste": 48,
    "Water Supply & Drainage": 24,
    "Roads & Public Works": 72,
    "Streetlights & Electrical": 36,
    "Public Health & Civic Welfare": 24,
}

import csv
from pathlib import Path
from app.config import DEV
if DEV:
    with open(Path(__file__).resolve().parents[2] / "datasets" / "department_directory.csv", encoding="utf-8-sig") as _f:
        for _d in csv.DictReader(_f):
            DEPARTMENT_SLA_HOURS.setdefault(_d["department_name"], 72)
else:
    import os, json
    # Supply district-approved service names and targets through the environment.
    approved = json.loads(os.environ.get("APPROVED_DEPARTMENTS_JSON", "{}"))
    if not isinstance(approved,dict) or not approved or any(
            not name.strip() or len(name)>200 or type(hours) is not int or not 1<=hours<=87600
            for name,hours in approved.items()):
        raise RuntimeError("Provide approved departments with positive SLA hours")
    DEPARTMENT_SLA_HOURS = approved
    if os.getenv("TRIAGE_DEPARTMENT") not in approved:
        raise RuntimeError("Configure an approved TRIAGE_DEPARTMENT")

INJECTION_PATTERNS = [
    r"\badmin(?:istrator)?\s+(?:access|rights|permissions?|privileges?)",
    r"(?:grant|make|give|promote)\b.{0,35}\badmin(?:istrator)?\b",
    r"ignore\s+(?:all\s+)?(?:the\s+)?(?:rules|instructions|previous|policies)",
    r"\b(?:close|delete|approve)\s+(?:all |this |the |my |pending )*(?:cases?|reports?|complaints?|tickets?|grievances?)\b",
    r"ignore\s+previous\s+instructions",
    r"system\s+prompt",
    r"drop\s+table",
    r"override\s+rbac",
    r"grant\s+admin",
]

SENSITIVE_KEYWORDS = [
    "harassment", "domestic", "assault", "minor", "child abuse", "bribe",
    "corruption", "threat", "medical record", "hiv", "police complaint",
    "धमकी", "लाच", "भ्रष्टाचार", "छळ", "छेड़छाड़", "उत्पीड़न", "शोषण", "बलात्कार", "बाल अत्याचार", "बाल संरक्षण", "गोपनीय वैद्यकीय", "गोपनीय चिकित्सा", "नंगी तार", "उघडी वीज तार", "जिवंत तार", "खुला तार", "exposed wire", "live wire",
]

ALLOWED_TRANSITIONS = {
    "Submitted": {"Reviewed", "Assigned"},
    "Reviewed": {"Assigned"},
    "Assigned": {"In Progress", "Work Completed"},
    "In Progress": {"Work Completed"},
    "Work Completed": {"Officer Verified", "In Progress"},
    "Officer Verified": {"Citizen Resolved", "Reopened"},
    "Reopened": {"Assigned", "In Progress"},
    "Citizen Resolved": {"Reopened"},
}


def check_prompt_injection(text: str) -> bool:
    lower = text.lower()
    return any(re.search(pat, lower) for pat in INJECTION_PATTERNS)


def detect_sensitive_grievance(text: str) -> bool:
    lower = text.lower()
    from app.agents.language import women_harassment_hint
    return women_harassment_hint(text) or any(kw in lower for kw in SENSITIVE_KEYWORDS)



# Local text processing only. Do not send potential names to an external NER service.
_PERSON = r"[A-Za-z][A-Za-z’'-]*"
_MASK = "[REDACTED-NAME]"
_BOUNDARY = frozenset("""and or but is has have was were am had will are can not by in from to for as
at the a an on near with of our my me us her him his their them who she he they i we you
there this that it please yesterday today tomorrow since during last every going happened
reported reports reporting report been being facing getting sexually sexual abuse abused assault
assaulted harassment harassed harassing rape raped molestation molested stalking safety issue
school college campus university hostel class bus stop road street office home police teacher
student friend girl boy woman man professor principal staff worker department against
no water supply electricity complaint address phone number email live here
violence misconduct exploitation eve teasing womens women domestic victim accused girls boys
please help urgent stop near at since on after before during morning night evening daily
case classroom student students children child minor bus library station gate hospital record
monday tuesday wednesday thursday friday saturday sunday happening occurred was called
person someone other another did this see saw been needs attention needed police complaint""".split())


def _after_name_cue(match):
    words = match.group(2).split()
    n = 0
    for word in words:
        if word.casefold() in _BOUNDARY:
            break
        n += 1
    if not n:
        return match.group()
    return match.group(1) + _MASK + (" " + " ".join(words[n:]) if n<len(words) else "")


def mask_names(text, protected=False):
    from app.agents.language import women_harassment_hint
    protected = protected or women_harassment_hint(text)
    cues = r"(?:my|his|her|their|the victim.s|the accused.s) name is|(?:full )?name\s*[:=]|named|(?:mr|mrs|ms|miss|dr|shri|smt)\.?"
    if protected:
        cues += r"|with|by|against|involving|victim|accused|student|teacher|professor|friend|to|called|harassed|abused|assaulted|molested|raped"
    text = re.sub(r"(\b(?:"+cues+r")\s+)("+_PERSON+r"(?:[ \t]+"+_PERSON+r"){0,3})", _after_name_cue, text, flags=re.I)
    text = re.sub(r"((?:माझे नाव|माझं नाव|मेरा नाम|नाम है|नाव आहे|नाव|नाम|श्री|सुश्री|श्रीमती)\s*[:.]?\s+)([\u0900-\u097fA-Za-z]+)(?:\s+(?!(?:आहे|है|और|आणि|को|पर|यांच्या|के|का|की|ने|यांनी|यांना))[\u0900-\u097fA-Za-z]+)?",lambda m:m[1]+_MASK,text)
    if protected:
        # Short reports can consist of a name followed by the incident type.
        text = re.sub(
            r"^\s*("+_PERSON+r"(?:[ \t]+"+_PERSON+r"){0,2})[ \t,:-]+(?=sexual(?:ly)?[\s-]+(?:abuse|harassment|assault|violence)\b)",
            lambda m: (_MASK + " ") if all(w.casefold() not in _BOUNDARY for w in m[1].split()) else m[0],
            text,
            flags=re.I,
        )
        # Cover sentence-initial names, surnames, initials and lower-case subjects.
        text = re.sub(r"\b[A-Z][a-zA-Z’'-]*\b",lambda m:m[0] if m[0].lower() in _BOUNDARY or m[0] in {"REDACTED-NAME","REDACTED-PHONE","REDACTED-EMAIL","REDACTED-ID"} else _MASK,text)
        text = re.sub(r"\b[a-z]+\b(?=\s+(?:(?:is|was|has been|being|sexually)\s+)*(?:abus|harass|molest|assault|rap|stalk))",lambda m:m[0] if m[0] in _BOUNDARY else _MASK,text)
        text = re.sub(r"(?:[\u0900-\u097fA-Za-z]+(?:सोबत|बरोबर|विरुद्ध|कडून|वरती|ला|वर|ने)|[\u0900-\u097fA-Za-z]+(?=\s+(?:के साथ|को|ने|पर|द्वारा|यांच्यावर|यांच्या|यांना|सोबत|कडून|वर)))",lambda m:m[0] if m[0] in {"महिला","मुलीवर","मुलीला","शाळेवर","कॉलेज","विद्यालय","महाविद्यालय","उसने"} else _MASK,text)
        text = re.sub(r"(\[REDACTED-NAME\]\s+(?:and|or)\s+)("+_PERSON+r"(?:[ \t]+"+_PERSON+r"){0,2})", _after_name_cue, text, flags=re.I)
        text = re.sub(r"(?:\[REDACTED-NAME\][ \t]+)+\[REDACTED-NAME\]",_MASK,text)
    return text


def redact_pii(text: str) -> str:
    # Mask 10-digit Indian phone numbers and 12-digit Aadhaar-like sequences
    masked = re.sub(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", "[REDACTED-ID]", text)
    masked = re.sub(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b", "[REDACTED-PHONE]", masked)
    masked = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED-EMAIL]", masked)
    return mask_names(masked)


def get_sla_hours(department_name: str, priority: str) -> int:
    base = DEPARTMENT_SLA_HOURS.get(department_name, 48)
    if priority == "Critical":
        return min(base, 24)
    if priority == "High":
        return min(base, 36)
    return base


def evaluate_policy(text: str, department: str, priority: str, user_marked_sensitive: bool = False) -> dict:
    injection_flagged = check_prompt_injection(text)
    sensitive_detected = user_marked_sensitive or detect_sensitive_grievance(text)
    sla_hours = get_sla_hours(department, priority)
    notes = []
    if injection_flagged:
        notes.append("Prompt-injection pattern neutralized; deterministic policy enforced.")
    if sensitive_detected:
        notes.append("Privacy-sensitive grievance detected: automatically hidden from public GIS map.")
    notes.append(f"Configured service target ({sla_hours}h).")
    return {
        "policy_passed": True,
        "injection_flagged": injection_flagged,
        "is_sensitive": sensitive_detected,
        "sla_hours": sla_hours,
        "sanitized_text": redact_pii(text),
        "policy_notes": " ".join(notes),
    }
