"""Versioned configuration overlays. The V1 retrieval corpus stays immutable."""
import hashlib
import json
import re
from datetime import timedelta

from sqlalchemy import select, text
from app.config import BASE_DIR, DEV
from app.models import CategoryPolicy, CivicDepartment, Grievance, Department
from app.models.policy import PolicyRelease
from app.services.civic_data import SCHEMAS, boolean, identifier, positive, read_rows, require, key

ROOT = BASE_DIR / "datasets" / "updates"
MASTER = "grievance_category_master.csv"
DIRECTORY = "department_directory.csv"
FILES = (DIRECTORY, MASTER, "fields.csv", "local_rules.csv")


def validate(version, folder, replacement=None):
    extra = {2: "", 3: " evidence_mode", 4: " evidence_mode escalation_hours"}[version]
    schemas = {DIRECTORY: SCHEMAS[DIRECTORY], MASTER: SCHEMAS[MASTER] + " required_fields" + extra,
               "fields.csv": "field_id prompt type constraint",
               "local_rules.csv": "category_id taluka department_id sla_days require_review"}
    departments, categories, fields, rules = {}, {}, {}, {}
    names, hooks = set(), set()
    for filename in (DIRECTORY, "fields.csv", MASTER, "local_rules.csv"):
        path = replacement if filename == MASTER and replacement else folder / filename
        rows, _ = read_rows(path, schemas[filename], ("constraint", "required_fields"))
        for line, row in enumerate(rows, 2):
            try:
                if filename == DIRECTORY:
                    did = identifier(row["department_id"])
                    name, hook = row["department_name"], row["mock_webhook_id"]
                    require(did not in departments and key(name) not in names and hook not in hooks, "duplicate department or webhook")
                    require(len(name) <= 200 and not boolean(row["is_real_contact"]) and hook.startswith("MOCK-")
                            and row["contact_email_demo"].endswith(".invalid"), "expected mock department contact")
                    zones = [v.strip() for v in row["jurisdiction_mapping"].split(":")[-1].split(";")]
                    require(all(zones) and len(set(zones)) == len(zones), "invalid jurisdiction")
                    departments[did] = dict(name=name, zones=zones, webhook=hook)
                    names.add(key(name))
                    hooks.add(hook)
                elif filename == "fields.csv":
                    fid = identifier(row["field_id"])
                    require(fid not in fields, "duplicate field ID")
                    kind, constraint = row["type"], row["constraint"]
                    if kind == "integer":
                        require(re.fullmatch(r"-?\d+\.\.-?\d+", constraint), "invalid integer range")
                        low, high = map(int, constraint.split(".."))
                        require(low <= high, "reversed integer range")
                    elif kind == "enum":
                        choices = constraint.split("|")
                        require(all(choices) and len(set(choices)) == len(choices), "invalid choices")
                    else:
                        require(kind in ("boolean", "text") and not constraint, "invalid type or constraint")
                    fields[fid] = row
                elif filename == MASTER:
                    cid = identifier(row["category_id"])
                    require(cid not in categories, "duplicate category ID")
                    did = row["responsible_department_id"]
                    require(did in departments and departments[did]["name"] == row["responsible_department"], "unknown or mismatched department")
                    sensitive, hide, auto = [boolean(row[k]) for k in ("sensitive", "identity_hiding", "auto_resolution_allowed")]
                    require(not (auto and (sensitive or hide)), "unsafe closure permission for protected category")
                    required = row["required_fields"].split("|") if row["required_fields"] else []
                    require(len(required) == len(set(required)) and all(k in fields for k in required), "unknown or repeated required field")
                    evidence = row.get("evidence_mode", "original")
                    require(evidence in (("before_after", "officer_note") if version >= 3 else ("original",)), "invalid evidence mode")
                    hours = row.get("escalation_hours", "24|12").split("|")
                    require(len(hours) == 2, "expected two escalation windows")
                    require(row["default_priority"] in ("LOW","MEDIUM","HIGH","CRITICAL"), "invalid priority")
                    require(len(row["subcategory"]) <= 120, "subcategory too long")
                    categories[cid] = dict(category_id=cid, category=row["category"], subcategory=row["subcategory"],
                        department_id=did, sla_days=positive(row["sla_days"]), sensitive=sensitive, identity_hiding=hide,
                        default_priority=row["default_priority"], auto_resolution_allowed=auto, policy_note=row["policy_note"],
                        default_assignee=row["default_assignee"], required=required, evidence_mode=evidence,
                        escalation_hours=[positive(value) for value in hours])
                else:
                    cid, taluka, did = row["category_id"], row["taluka"], row["department_id"]
                    require(cid in categories and did in departments, "unknown category or department")
                    require(taluka in departments[did]["zones"], "unknown taluka")
                    local = rules.setdefault(cid, {})
                    require(taluka not in local, "duplicate local rule")
                    local[taluka] = dict(department_id=did, sla_days=positive(row["sla_days"]), require_review=boolean(row["require_review"]))
            except ValueError as exc:
                raise ValueError(f"{filename}, row {line}: {exc}") from exc
    require(len(categories) == 20 + version * 10 and len(departments) == 28 and len(fields) == version * 2
            and sum(map(len, rules.values())) == len(categories)*4, "Incomplete policy snapshot")
    return dict(version=version, departments=departments, categories=categories, fields=fields, rules=rules)


def baseline(db):
    from app.services.civic_data import category_metadata
    depts = {d.department_id: dict(name=d.department_name, webhook=d.mock_webhook_id,
             zones=[t.strip() for t in d.jurisdiction_mapping.split(":")[-1].split(";")])
             for d in db.scalars(select(CivicDepartment))}
    cats = {p.category_id: dict(category_metadata(db, p), required=[], evidence_mode="original", escalation_hours=[24,12])
            for p in db.scalars(select(CategoryPolicy))}
    return dict(version=1, departments=depts, categories=cats, rules={}, fields={})


def lock(db):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7012)"))
    else:
        db.execute(text("UPDATE demo_dataset_manifest SET id=id WHERE id=1"))


def active(db):
    if not DEV:
        return None
    return db.scalar(select(PolicyRelease.snapshot).order_by(PolicyRelease.version.desc()).limit(1))


def effective(snapshot, cid, taluka):
    if not snapshot or cid not in snapshot["categories"]:
        return None
    p = snapshot["categories"][cid].copy()
    local = snapshot["rules"].get(cid, {}).get(taluka)
    if local:
        p.update(local)
    dept = snapshot["departments"][p["department_id"]]
    if local:
        p["default_assignee"] = dept["name"] + " - Duty Officer (Demo)"
    p.update(version=snapshot["version"], department=dept["name"], sla_hours=p["sla_days"]*24,
             local=bool(local), jurisdiction=taluka in dept["zones"], source="SYNTHETIC_DEMO",
             fields=[snapshot["fields"][k] for k in p["required"]], webhook=dept["webhook"])
    p["review"] = bool(p.get("require_review") or p["sensitive"] or p["identity_hiding"] or not p["auto_resolution_allowed"] or p["default_priority"] == "CRITICAL")
    return p


def valid(field, value):
    kind, constraint = field["type"], field["constraint"]
    if kind == "text":
        return isinstance(value, str) and bool(value.strip())
    if kind == "boolean":
        return type(value) is bool
    if kind == "integer":
        low, high = map(int, constraint.split(".."))
        return type(value) is int and low <= value <= high
    return isinstance(value, str) and value in constraint.split("|")


def pending(policy, answers):
    return [f for f in policy.get("fields", []) if not valid(f, answers.get(f["field_id"]))]


def fingerprint(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def summary(policy, answers):
    return dict(version=policy["version"], owner=policy["default_assignee"], local=policy["local"],
                evidence=policy["evidence_mode"], escalation_hours=policy["escalation_hours"],
                missing=pending(policy, answers))


def open_cases(db, writing=False):
    query = select(Grievance).where(Grievance.status != "Citizen Resolved").order_by(Grievance.id)
    return db.scalars(query.with_for_update() if writing else query).all()


def migrate(db, snapshot):
    from app.services import action_engine
    from app.services.civic_data import resolve_policy
    from app.agents.impact import impact_priority
    from app.agents.predictive_agent import compute_sla_risk_score
    from datetime import datetime, timezone
    departments = {d.name:d for d in db.scalars(select(Department))}
    for dept in snapshot["departments"].values():
        if dept["name"] not in departments:
            departments[dept["name"]] = Department(name=dept["name"])
            db.add(departments[dept["name"]])
    db.flush()
    changes = []
    digest = fingerprint(snapshot)
    for g in open_cases(db, True):
        history = action_engine.timeline(g)
        first = history[0] if history else {}
        cid = first.get("category_id")
        p = effective(snapshot, cid, g.ward)
        if not p:
            if history:
                first["review"] = True
                first["policy_gate_reasons"] = list(dict.fromkeys(first.get("policy_gate_reasons", []) + ["UNKNOWN_CATEGORY"]))
                history.append(dict(stage="Policy updated", actor="Policy management", time=datetime.now(timezone.utc).isoformat(),
                                    note=f"V{snapshot['version']} requires manual classification"))
                g.timeline_json = json.dumps(history)
            changes.append(dict(reference=g.source_id, review=True, reason="Manual classification required"))
            continue
        previous = dict(department=g.department.name, deadline=str(g.sla_deadline), status=g.status,
                        owner=(first.get("policy_details") or {}).get("owner", g.department.name + " - Duty Officer (Demo)"),
                        review=first.get("review"), work_order=g.work_order_id)
        reasons = first.get("policy_gate_reasons", [])
        gate = resolve_policy(db, cid, g.ward, g.ai_confidence, g.is_sensitive, "PROMPT_INJECTION_FLAG" in reasons)
        impact = first.get("reported_impact") or {}
        g.priority = impact_priority(p["default_priority"].title(), impact.get("severity"), impact.get("affected_people_estimate"))
        if g.priority == "Critical" and "CRITICAL_PRIORITY" not in gate["reason_codes"]:
            gate["reason_codes"].append("CITIZEN_REPORTED_HAZARD")
        if g.department.name != p["department"]:
            g.department = departments[p["department"]]
            g.assigned_worker_id = g.assigned_worker_name = None
            g.work_order_id = g.work_order_instructions = None
            g.status = "Submitted"
        g.category = p["subcategory"]
        if g.status == "Officer Verified" and p["evidence_mode"] == "before_after" and not g.after_photo:
            g.status = "In Progress" if g.assigned_worker_id else "Submitted"
        if not (g.operations or {}).get("level"): g.sla_deadline = g.created_at + timedelta(days=p["sla_days"])
        g.sla_risk_score = compute_sla_risk_score(g.priority, g.status, g.sla_deadline, g.linked_count)["risk_score"]
        g.is_sensitive = gate["sensitive"]
        if g.is_sensitive:
            old_name = g.citizen_name
            g.citizen_name = "Identity protected"
            for event in history:
                if old_name and event.get("actor") == f"{old_name} (Citizen)":
                    event["actor"] = "Citizen"
            first.update(actor="Citizen", semantic_evidence=[], rag_guidance=None, model_assistance=None)
        details = summary(p, g.policy_answers or {})
        first.update(policy_details=details, policy_gate_reasons=gate["reason_codes"], review=bool(gate["reason_codes"]),
                     sla_forecast=None, policy_snapshot=digest)
        g.ai_reason = f"V{snapshot['version']} · {p['department']} · {p['sla_hours']}h"
        change = dict(reference=g.source_id, before=previous, department=g.department.name, owner=details["owner"],
                      deadline=str(g.sla_deadline), review=first["review"], missing=[f["prompt"] for f in details["missing"]])
        changes.append(change)
        history.append(dict(stage="Policy updated", actor="Policy management", time=datetime.now(timezone.utc).isoformat(),
                            note=g.ai_reason, previous=previous))
        g.timeline_json = json.dumps(history)
        from app.services.operations import sync_reply
        sync_reply(g)
        action_engine.emit(db, g, "POLICY_UPDATED", dedupe=str(snapshot["version"]))
    return changes

