import json
import re
import httpx

from app.policies.safety import DEPARTMENT_SLA_HOURS
from app.services.sovereign_ai import extract_structured_grievance


def _heuristic_extract(text: str) -> dict:
    lower = text.lower()
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", text))
    is_marathi = has_devanagari and bool(
        re.search(r"(आहे|कचरा|पाणी|खड्डा|रस्ता|वीज|दिवा|नाली|दिवसांपासून|माझ्या|जवळ|येत)", text)
    )
    language = "Marathi" if is_marathi else ("Hindi" if has_devanagari else "English")

    department = "Sanitation & Solid Waste"
    category = "Solid Waste Management"
    priority = "Medium"
    title = "Civic grievance reported in Nanded"

    if re.search(r"(water|pipe|leak|tap|पाणी|पाईप|पानी|गळती|burst|supply|tanker)", lower):
        department = "Water Supply & Drainage"
        category = "Water Pipeline Leakage"
        priority = "Critical" if re.search(r"(burst|flood|main|मोठी|heavy|contaminated|गंदा)", lower) else "High"
        title = "Water supply disruption / pipeline leakage reported"
    elif re.search(r"(light|lamp|pole|electric|wire|दिवा|वीज|बिजली|dark|streetlight|transformer)", lower):
        department = "Streetlights & Electrical"
        category = "Streetlight Fault"
        priority = "Critical" if re.search(r"(spark|wire|shock|fallen|खांब)", lower) else "Medium"
        title = "Non-functional streetlight or electrical hazard"
    elif re.search(r"(pothole|road|footpath|खड्डा|रस्ता|सड़क|broken road|divider|bridge)", lower):
        department = "Roads & Public Works"
        category = "Road Repair / Pothole"
        priority = "High" if re.search(r"(accident|deep|मोठा|junction|highway)", lower) else "Medium"
        title = "Damaged road surface / hazardous pothole reported"
    elif re.search(r"(garbage|trash|waste|drain|smell|कचरा|नाली|दुर्गंधी|सफाई|dirty|sewage|gutter)", lower):
        department = "Sanitation & Solid Waste"
        is_drain = bool(re.search(r"(drain|नाली|sewage|gutter)", lower))
        category = "Drainage Chokage" if is_drain else "Solid Waste Management"
        priority = "High" if re.search(r"(3|4|5|three|तीन|days|दिवसांपासून|hospital|school|overflow)", lower) else "Medium"
        title = (
            "Blocked drainage and sewage overflow in residential zone"
            if is_drain
            else "Uncollected garbage accumulation in residential area"
        )

    duration_m = re.search(r"(\d+|तीन|दोन|चार|two|three|four)\s*(days|day|दिवस|दिवसांपासून|दिन|hours)", text, re.I)
    reported_duration = duration_m.group(0) if duration_m else "Just reported"

    return {
        "title": title,
        "category": category,
        "department": department,
        "priority": priority,
        "language": language,
        "reported_duration": reported_duration,
        "confidence": 0.93,
        "engine": "deterministic-multilingual-nlp",
    }


def extract_grievance_with_ai(text: str) -> dict:
    """Sovereign model when configured, otherwise the rule-based multilingual extractor."""
    base = _heuristic_extract(text)
    out = extract_structured_grievance(text, list(DEPARTMENT_SLA_HOURS))
    if not out or out.get("department") not in DEPARTMENT_SLA_HOURS:
        return base
    base.update({k: out[k] for k in ("title", "category", "department", "language") if isinstance(out.get(k), str)})
    if out.get("priority") in ("Critical", "High", "Medium", "Low"):
        base["priority"] = out["priority"]
    base.update(engine="sovereign-llm", confidence=0.7)
    return base
