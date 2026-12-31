"""Identify independent service requests. Policy still owns department selection."""
import re
from app.services import live_policy

# The supplied policy has no domestic outage category. Use the electricity
# service directory for that task without claiming a streetlight was reported.
ISSUES = (
    ("C003","Repair pipe",r"pipe(?:line)? (?:burst|leak)|water leak|पाणी गळती|पाइप लीक"),
    ("C004","Restore water supply",r"\b(?:no|without|lack of|neither)\s+(?:drinking )?water\b|water (?:is |supply )?(?:not|unavailable|issue|problem|shortage|outage|supply)|(?:electricity|power) (?:or|and|nor|&) water|पाणी|पानी|पाणीपुरवठा"),
    ("power","Restore electricity supply",r"\b(?:no|without|neither) (?:electricity|power)\b|\b(?:electricity|power) (?:is |supply )?(?:unavailable|not|cut|outage|failure|issue|problem|supply|gone)|water (?:or|and|nor|&) (?:electricity|power)|वीज|बिजली|विद्युत"),
    ("C009","Inspect streetlight",r"street[ -]?light|पथदिव|स्ट्रीट लाइट"),
    ("C001","Restore road",r"pothole|damaged road|broken road|खड्ड|गड्ढ"),
    ("C006","Collect waste",r"garbage (?:not|collection)|missed waste|कचरा उचल|कूड़ा नहीं"),
    ("C008","Clear blocked drain",r"blocked drain|drainage (?:blocked|issue)|sewage overflow|नाली जाम|गटार तुंब"),
)

def detect(text):
    text = " ".join(text.casefold().split())
    found = {code:title for code,title,pattern in ISSUES if re.search(pattern,text)}
    if "C003" in found:
        found.pop("C004",None)
        if re.search(r"\broad\b",text):
            found["C001"]="Restore road"
    if "power" in found and re.search(r"(?:electricity|power) (?:is )?(?:fine|working|available|restored)",text):
        found.pop("power")
    if "C004" in found and re.search(r"water (?:is )?(?:fine|working|available|restored)",text):
        found.pop("C004")
    return found if len(found)>1 else {}

def plan(db, current, issues, lead, ward):
    if not issues or lead not in issues:
        return []
    snapshot=current or live_policy.baseline(db)
    tasks=[]
    for code,title in issues.items():
        rule=live_policy.effective(snapshot,"C009" if code=="power" else code,ward)
        if not rule or rule["sensitive"] or rule["identity_hiding"]:
            return []
        tasks.append(dict(title=title,department=rule["department"],hours=rule["sla_hours"],
                          requires=[1] if code=="C001" and "C003" in issues else []))
    return tasks if len({t["department"] for t in tasks})>1 else []

