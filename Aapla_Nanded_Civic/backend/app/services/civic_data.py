"""Validated, immutable synthetic dataset snapshot and deterministic policy lookup.

No data from this module is an instruction to contact a real service. Historical
rows are not operational grievances. The policy gate NEVER authorizes closure.
"""
import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from app.config import DEV
from app import config
from app.models import DatasetManifest, CivicDepartment, CivicJurisdiction, CategoryPolicy, HistoricalCase

SOURCE = "SYNTHETIC_DEMO"
PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
MIN_CONFIDENCE = 0.80  # conservative synthetic-evaluation threshold; not field validated
SCHEMAS = {
    "department_directory.csv": "department_id department_name service_scope jurisdiction_type jurisdiction_mapping contact_email_demo contact_channel mock_webhook_id is_real_contact notes",
    "grievance_category_master.csv": "category_id category subcategory responsible_department_id responsible_department default_assignee sla_days sensitive identity_hiding default_priority auto_resolution_allowed policy_note",
    "mock_grievance_history.csv": "grievance_id complaint_text category_id category subcategory department_id broad_location_taluka broad_location_locality submission_date resolution_date status resolution_text citizen_feedback priority sla_days sensitive identity_hiding resolution_actor ai_auto_closed data_origin",
}


def key(value: str) -> str:
    return " ".join(value.split()).casefold()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def boolean(value):
    require(value.casefold() in {"true", "false"}, "invalid boolean")
    return value.casefold() == "true"


def positive(value):
    require(value.isascii() and value.isdigit() and 0 < int(value) <= 3650, "invalid SLA days")
    return int(value)


def identifier(value):
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value) is not None, "invalid identifier")
    return value


def read_rows(path, required, optional=()):
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames or []
    require(len(fields) == len(set(fields)) and set(fields) == set(required.split()), f"{path.name}: unexpected columns")
    rows = []
    for line, row in enumerate(reader, 2):
        require(None not in row and all(v is not None for v in row.values()), f"{path.name}:{line}: invalid row width")
        row = {k: v.strip() for k, v in row.items()}
        require(all(v for k, v in row.items() if k not in optional), f"{path.name}:{line}: missing field")
        rows.append(row)
    require(bool(rows), f"{path.name}: empty dataset")
    return rows, hashlib.sha256(raw).hexdigest()


@dataclass
class Snapshot:
    fingerprint: str
    hashes: dict
    departments: list
    jurisdictions: list
    policies: list
    cases: list


def load_snapshot(directory: Path, approved=False) -> Snapshot:
    """Validate all rows and joins before touching the database."""
    directory = Path(directory)
    data, hashes = {}, {}
    for name, schema in SCHEMAS.items():
        optional = ("resolution_date", "resolution_text") if name.startswith("mock_") else ()
        filename = "approved_grievance_history.csv" if approved and name.startswith("mock_") else name
        data[name], hashes[filename] = read_rows(directory / filename, schema, optional)

    depts, jurisdictions, policies, cases = {}, [], {}, {}
    zones, names, webhooks = {}, set(), set()
    for row in data["department_directory.csv"]:
        did = identifier(row["department_id"])
        name = row["department_name"]
        webhook = row["mock_webhook_id"]
        require(did not in depts and key(name) not in names and webhook not in webhooks, f"{did}: duplicate department/name/webhook")
        require(not boolean(row["is_real_contact"]) and row["contact_email_demo"].casefold().endswith(".invalid")
                and webhook.startswith("MOCK-"), f"{did}: non-mock contact forbidden")
        # Dataset format includes a descriptive prefix followed by semicolon-separated names.
        mapping = row["jurisdiction_mapping"]
        talukas = [v.strip() for v in mapping.split(":", 1)[-1].split(";")]
        normalized = {key(v): v for v in talukas}
        require(all(talukas) and len(normalized) == len(talukas), f"{did}: invalid taluka list")
        declared = re.match(r"All (\d+) sample talukas:", mapping, re.I)
        require(not declared or int(declared.group(1)) == len(talukas), f"{did}: inconsistent taluka count")
        zones[did] = normalized
        depts[did] = {k: v for k, v in row.items() if k != "is_real_contact"}
        names.add(key(name)); webhooks.add(webhook)
        jurisdictions.extend(dict(department_id=did, taluka=v, taluka_key=k) for k, v in normalized.items())

    for row in data["grievance_category_master.csv"]:
        cid = identifier(row["category_id"])
        did = row["responsible_department_id"]
        require(cid not in policies, f"{cid}: duplicate category")
        require(did in depts and row["responsible_department"] == depts[did]["department_name"], f"{cid}: invalid department mapping")
        sensitive, hide, auto = (boolean(row[k]) for k in ("sensitive", "identity_hiding", "auto_resolution_allowed"))
        require(not auto or not (sensitive or hide), f"{cid}: protected case cannot be auto-resolution eligible")
        require(row["default_priority"] in PRIORITIES, f"{cid}: invalid priority")
        policies[cid] = dict(category_id=cid, category=row["category"], subcategory=row["subcategory"],
                             department_id=did, default_assignee=row["default_assignee"], sla_days=positive(row["sla_days"]),
                             sensitive=sensitive, identity_hiding=hide, auto_resolution_allowed=auto,
                             default_priority=row["default_priority"], policy_note=row["policy_note"])

    for row in data["mock_grievance_history.csv"]:
        gid = identifier(row["grievance_id"])
        cid, did = row["category_id"], row["department_id"]
        require(gid not in cases, f"{gid}: duplicate historical ID")
        require(row["data_origin"] == ("DISTRICT_APPROVED" if approved else SOURCE) and cid in policies and did in depts, f"{gid}: invalid source or reference")
        policy = policies[cid]
        require(did == policy["department_id"] and row["category"] == policy["category"]
                and row["subcategory"] == policy["subcategory"], f"{gid}: inconsistent category/department")
        require(key(row["broad_location_taluka"]) in zones[did], f"{gid}: location outside jurisdiction")
        sensitive, hide, auto = (boolean(row[k]) for k in ("sensitive", "identity_hiding", "ai_auto_closed"))
        sla = positive(row["sla_days"])
        require((sensitive, hide, sla) == (policy["sensitive"], policy["identity_hiding"], policy["sla_days"]),
                f"{gid}: historical policy mismatch")
        require(row["priority"] in PRIORITIES, f"{gid}: invalid priority")
        submitted = date.fromisoformat(row["submission_date"])
        resolved = date.fromisoformat(row["resolution_date"]) if row["resolution_date"] else None
        status, actor = row["status"], row["resolution_actor"]
        require(status in {"Submitted", "In Progress", "Resolved", "Closed"}, f"{gid}: invalid status")
        require(bool(resolved) == (status in {"Resolved", "Closed"}), f"{gid}: inconsistent resolution status")
        require(not resolved or resolved >= submitted, f"{gid}: resolution precedes submission")
        require(actor in ({"HUMAN_OFFICER", "NOT_RESOLVED"} if approved else {"HUMAN_OFFICER", "AI_SYSTEM_DEMO", "NOT_RESOLVED"}) and
                (actor == "NOT_RESOLVED") == (resolved is None) and auto == (actor == "AI_SYSTEM_DEMO"),
                f"{gid}: inconsistent actor/outcome")
        require(not auto or (policy["auto_resolution_allowed"] and not (sensitive or hide)), f"{gid}: prohibited AI closure")
        cases[gid] = dict(grievance_id=gid, complaint_text=row["complaint_text"], category_id=cid, department_id=did,
                          taluka=zones[did][key(row["broad_location_taluka"])], locality=row["broad_location_locality"],
                          submission_date=submitted, resolution_date=resolved, status=status, resolution_text=row["resolution_text"],
                          citizen_feedback=row["citizen_feedback"], priority=row["priority"], sla_days=sla,
                          sensitive=sensitive, identity_hiding=hide, resolution_actor=actor, ai_auto_closed=auto)
    fingerprint = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    if approved:
        require(fingerprint == config.APPROVED_DATA_SHA256, "Approved knowledge snapshot fingerprint mismatch")
        import os
        permitted=json.loads(os.environ.get("APPROVED_DEPARTMENTS_JSON","{}"))
        require(all(d["department_name"] in permitted for d in depts.values()), "Department not approved")
    return Snapshot(fingerprint, hashes, list(depts.values()), jurisdictions, list(policies.values()), list(cases.values()))


def import_snapshot(db: Session, snapshot: Snapshot) -> str:
    """Caller owns transaction. Single snapshot; different bytes require a fresh demo DB."""
    if not DEV and (not config.APPROVED_DATA_DIR or snapshot.fingerprint!=config.APPROVED_DATA_SHA256):
        raise RuntimeError("Unapproved dataset import blocked")
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7051)"))
    elif db.get_bind().dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    manifest = db.get(DatasetManifest, 1)
    groups = [(CivicDepartment, snapshot.departments), (CivicJurisdiction, snapshot.jurisdictions),
              (CategoryPolicy, snapshot.policies), (HistoricalCase, snapshot.cases)]
    if manifest:
        require(manifest.fingerprint == snapshot.fingerprint and manifest.source == (SOURCE if DEV else "DISTRICT_APPROVED"), "Dataset differs from imported snapshot; use a fresh demo database")
        for model, rows in groups:
            require(db.scalar(select(func.count()).select_from(model)) == len(rows), "Dataset snapshot incomplete")
        return "unchanged"
    for model, rows in groups:
        require(db.scalar(select(func.count()).select_from(model)) == 0, "Unexpected existing demo rows")
        db.add_all(model(**row) for row in rows)
        db.flush()
    db.add(DatasetManifest(id=1, source=SOURCE if DEV else "DISTRICT_APPROVED", fingerprint=snapshot.fingerprint, file_hashes=json.dumps(snapshot.hashes, sort_keys=True)))
    db.flush()
    return "imported"


def knowledge_source(db):
    with db.no_autoflush:
        manifest=db.get(DatasetManifest,1)
    if not manifest:return None
    if DEV:return SOURCE if manifest.source==SOURCE else None
    if config.APPROVED_DATA_DIR and manifest.source=="DISTRICT_APPROVED" and manifest.fingerprint==config.APPROVED_DATA_SHA256:return "DISTRICT_APPROVED"
    return None

def knowledge_enabled(db):
    return knowledge_source(db) is not None

def policy_record(db: Session, category_id: str):
    if not knowledge_enabled(db):
        return None
    return db.get(CategoryPolicy, category_id.strip().upper())


def category_metadata(db: Session, policy: CategoryPolicy) -> dict:
    dept = db.get(CivicDepartment, policy.department_id)
    return dict(source=knowledge_source(db), category_id=policy.category_id, category=policy.category, subcategory=policy.subcategory,
                department_id=policy.department_id, department=dept.department_name, default_assignee=policy.default_assignee,
                sla_days=policy.sla_days, sla_hours=policy.sla_days * 24, sensitive=policy.sensitive,
                identity_hiding=policy.identity_hiding, default_priority=policy.default_priority,
                auto_resolution_allowed=policy.auto_resolution_allowed, policy_note=policy.policy_note)


def resolve_policy(db: Session, category_id: str | None, taluka: str | None, confidence: float | None,
                   user_marked_sensitive=False, injection_flagged=False):
    """Advisory only: a caller-provided confidence is not an action credential."""
    from app.services.live_policy import active, effective
    current = active(db)
    if current:
        from types import SimpleNamespace
        metadata = effective(current, category_id, taluka)
        policy = SimpleNamespace(**metadata) if metadata else None
    else:
        policy = policy_record(db, category_id) if category_id else None
        metadata = category_metadata(db, policy) if policy else None
    reasons = []
    if policy is None:
        reasons.append("UNKNOWN_CATEGORY")
    if confidence is None or not math.isfinite(confidence) or not MIN_CONFIDENCE <= confidence <= 1:
        reasons.append("LOW_OR_UNKNOWN_CONFIDENCE")
    protected = bool(user_marked_sensitive or not policy or policy.sensitive or policy.identity_hiding)
    if protected:
        reasons.append("PROTECTED_OR_UNCLASSIFIED")
    if injection_flagged:
        reasons.append("PROMPT_INJECTION_FLAG")
    jurisdiction = bool(policy and taluka and db.scalar(select(CivicJurisdiction.department_id).where(
        CivicJurisdiction.department_id == policy.department_id, CivicJurisdiction.taluka_key == key(taluka))))
    if current and metadata:
        jurisdiction = metadata["jurisdiction"]
        if metadata.get("require_review"):
            reasons.append("LOCAL_REVIEW")
    if not jurisdiction:
        reasons.append("UNKNOWN_OR_OUTSIDE_JURISDICTION")
    if policy and policy.default_priority == "CRITICAL":
        reasons.append("CRITICAL_PRIORITY")
    if policy and not policy.auto_resolution_allowed:
        reasons.append("AUTO_RESOLUTION_DISABLED")
    return dict(source=knowledge_source(db) or "UNAVAILABLE", policy=metadata,
                jurisdiction_match=jurisdiction, sensitive=protected,
                identity_hiding=bool(not policy or policy.identity_hiding or user_marked_sensitive),
                requires_human_review=bool(reasons), reason_codes=reasons,
                routine_candidate=not reasons, auto_close_authorized=False, auto_reject_authorized=False,
                requires_citizen_confirmation=True, requires_resolution_verification=True,
                confidence_threshold=MIN_CONFIDENCE)


def authoritative_match(db: Session, proposal: dict | None):
    """Bind a legacy classifier proposal to the validated DB policy, never trust its policy fields."""
    if not knowledge_enabled(db) or proposal is None:
        return None
    policy = policy_record(db, proposal["category_id"])
    if not policy:
        return None
    out = category_metadata(db, policy)
    out["category"] = out["subcategory"]  # existing UI expects subcategory label
    out["priority"] = policy.default_priority.title()
    out["confidence"] = proposal["confidence"]
    out["rule_proposal"] = bool(proposal.get("rule_proposal"))
    return out


def historical_precedents(db: Session, query_text: str, category_id: str, limit: int = 3, query_vector=None):
    """Retrieve eligible, completed precedent by versioned latent-semantic vector."""
    from app.services.semantic_memory import retrieve
    return retrieve(db, query_text, category_id, limit, query_vector)
