"""Local reference model. No inference data leaves the device.
Training/calibration/evaluation are distinct deterministic stratified splits of synthetic history.
"""
import csv
from pathlib import Path
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import log_loss, accuracy_score
from app.config import KNOWLEDGE_DATA_DIR, DEV, APPROVED_MODEL_VALIDATED
from app.policies.safety import redact_pii
from .language import normalize, regional, recognized_concepts, women_harassment_hint, short_report_hint, ALIASES

DIR=KNOWLEDGE_DATA_DIR
if DIR and not DEV:
    from app.services.civic_data import load_snapshot
    load_snapshot(DIR,approved=True)
def _read(name):
    with open(Path(DIR)/name,encoding="utf-8-sig") as f: return list(csv.DictReader(f))
CATS={c["category_id"]:c for c in _read("grievance_category_master.csv")} if DIR else {}
DEPTS={d["department_id"]:d["department_name"] for d in _read("department_directory.csv")} if DIR else {}
HIST=_read("mock_grievance_history.csv" if DEV else "approved_grievance_history.csv") if DIR else []
if not DEV:
    HIST=[{**h,"complaint_text":redact_pii(h["complaint_text"])} for h in HIST if h["sensitive"].lower()=="false" and h["identity_hiding"].lower()=="false"]
yes=lambda v:v.strip().lower()=="true"
MODEL=None
TEMP=1.0
METRICS={"available":False}
def build(texts,labels):
    return make_pipeline(TfidfVectorizer(ngram_range=(1,2),stop_words="english",sublinear_tf=True),
        LogisticRegression(C=20,max_iter=2000,random_state=52)).fit([normalize(x) for x in texts],labels)
def probabilities(logits,temp):
    shifted=logits/temp
    shifted-=shifted.max(axis=-1,keepdims=True)
    exp=np.exp(shifted)
    return exp/exp.sum(axis=-1,keepdims=True)
from collections import Counter
label_counts=Counter(h["category_id"] for h in HIST)
# Abstain on rare classes and insufficient held-out stratified samples.
TRAINABLE=HIST if DEV else [h for h in HIST if label_counts[h["category_id"]]>=10]
if len({h["category_id"] for h in TRAINABLE})>=3:
    texts=np.array([h["complaint_text"] for h in TRAINABLE]); labels=np.array([h["category_id"] for h in TRAINABLE])
    train,hold=train_test_split(np.arange(len(texts)),test_size=.4,random_state=52,stratify=labels)
    cal,test=train_test_split(hold,test_size=.5,random_state=52,stratify=labels[hold])
    MODEL=build(texts[train],labels[train])
    c=MODEL.decision_function([normalize(x) for x in texts[cal]])
    TEMP=min(np.linspace(.65,2.5,38),key=lambda t:log_loss(labels[cal],probabilities(c,t),labels=MODEL.classes_))
    t=MODEL.decision_function([normalize(x) for x in texts[test]])
    pred=probabilities(t,TEMP)
    METRICS={"available":True,"train":len(train),"calibration":len(cal),"test":len(test),
        "accuracy":round(float(accuracy_score(labels[test],MODEL.classes_[pred.argmax(axis=1)])),4),
        "log_loss":round(float(log_loss(labels[test],pred,labels=MODEL.classes_)),4),
        "uncalibrated_log_loss":round(float(log_loss(labels[test],probabilities(t,1.0),labels=MODEL.classes_)),4),
        "temperature":round(float(TEMP),3),"source":"synthetic stratified split; template overlap possible" if DEV else "approved stratified internal split; independent field evaluation required"}

def classify(text):
    if not MODEL:return None
    norm=normalize(text)
    concepts=recognized_concepts(text)
    if DEV and not concepts and norm.strip(" .!?") in {"water issue", "water problem", "पाण्याची समस्या", "पानी की समस्या"}:
        concepts=["water supply irregular"]
    water_concepts={"pipeline leaking","water supply irregular","contaminated water quality"}
    water_hint=DEV and len(concepts)==1 and concepts[0] in water_concepts
    women_hint = DEV and women_harassment_hint(text)
    hint = short_report_hint(text) if DEV and not concepts else None
    if DEV and len(concepts)==1 and not water_hint:
        hint = f"C{list(ALIASES).index(concepts[0])+1:03d}"
    if not (water_hint or women_hint or hint) and MODEL[0].transform([norm]).nnz<2:return None
    p=probabilities(MODEL.decision_function([norm]),TEMP)[0]; i=p.argmax()
    predicted_index=i
    rule_proposal=False
    if women_hint and "C017" in MODEL.classes_:
        i=list(MODEL.classes_).index("C017")
        rule_proposal=True
    elif hint and hint in MODEL.classes_:
        i=list(MODEL.classes_).index(hint)
        rule_proposal=True
    elif water_hint or regional(text) and DEV:
        if len(concepts)!=1:return None
        # Explicit domain phrase proposes a policy label (never its policy flags).
        # Use the classifier's score for that label, capped because no regional validation exists.
        mapped={concept:f"C{n:03d}" for n,concept in enumerate(ALIASES,1)}[concepts[0]]
        if mapped not in MODEL.classes_:return None
        i=list(MODEL.classes_).index(mapped)
        rule_proposal=True
    c=CATS[MODEL.classes_[i]]
    score=min(float(p[i]),.99)
    if hint and i!=predicted_index:score=min(score,.79)
    if women_hint or water_hint and (i!=predicted_index or not recognized_concepts(text)):score=min(score,.79)
    if regional(text) or (not DEV and not APPROVED_MODEL_VALIDATED):score=min(score,.79)
    if np.sort(p)[-1]-np.sort(p)[-2]<.15:score=min(score,.69)
    return {"category_id":c["category_id"],"category":c["subcategory"],
        "department":DEPTS[c["responsible_department_id"]],"priority":c["default_priority"].title(),
        "sla_hours":int(c["sla_days"])*24,"sensitive":yes(c["sensitive"]),
        "identity_hiding":yes(c["identity_hiding"]),"confidence":round(score,2),
        "confidence_basis":"women_safety_phrase_proposal" if women_hint else "regional_phrase_unvalidated" if regional(text) else "water_phrase_proposal" if water_hint else "civic_phrase_proposal" if hint else "temperature_calibrated_synthetic" if DEV else "approved_local_classifier",
        "model":"civic-tfidf-logreg-temperature-v2","rule_proposal":rule_proposal}

def similar(text,k=3):
    # Legacy helper used only by earlier clients, new memory queries validated DB rows.
    from .semantic import embedding, cosine
    q=embedding(text)
    if q is None:return []
    rows=[(cosine(q,embedding(h["complaint_text"])),h) for h in HIST if not yes(h["sensitive"]) and not yes(h["identity_hiding"])]
    return [{"id":h["grievance_id"],"title":h["complaint_text"],"status":h["status"],"department":DEPTS[h["department_id"]],"ward":h["broad_location_locality"],"similarity":round(s,3)} for s,h in sorted(rows,key=lambda pair:-pair[0])[:k] if s>.2]
