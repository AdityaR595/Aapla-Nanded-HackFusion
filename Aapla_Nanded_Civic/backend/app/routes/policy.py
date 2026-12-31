from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.database import get_db
from app.models.policy import PolicyRelease
from app.services import live_policy as live
from app.services.civic_data import require
from app.services.security import require_roles, get_current_user
from app.routes.grievances import _find_grievance, _guard

router = APIRouter(prefix="/api/v1/policies", tags=["Policy management"])
admin = require_roles("admin")


class Update(BaseModel):
    version: int = Field(ge=2, le=4)
    files: dict[str, str] | None = None
    invalid_example: str | None = None
    digest: str | None = None


def parse(data):
    folder = live.ROOT / f"V{data.version}"
    try:
        if data.files is not None:
            require(set(data.files) == set(live.FILES), "Select exactly the four configuration CSVs")
            with TemporaryDirectory() as tmp:
                for name in live.FILES:
                    (Path(tmp)/name).write_bytes(data.files[name].encode("utf-8"))
                return live.validate(data.version, Path(tmp))
        replacement = None
        if data.invalid_example:
            require(data.version == 3 and data.invalid_example in ("duplicate_id","unknown_department","unknown_field","unsafe_closure"), "Invalid test selection")
            replacement = live.ROOT / "invalid_V3" / (data.invalid_example + ".csv")
        return live.validate(data.version, folder, replacement)
    except (ValueError, csv.Error, OSError) as exc:
        raise HTTPException(422, str(exc) if isinstance(exc, ValueError) else "Unreadable policy CSV") from exc


@router.get("/catalog")
def catalog(db=Depends(get_db), user=Depends(get_current_user)):
    current = live.active(db) or live.baseline(db)
    return {"version":current["version"], "categories":[{"id":cid, "name":p["subcategory"]}
            for cid,p in current["categories"].items()]}


@router.get("")
def dashboard(db=Depends(get_db), user=Depends(admin)):
    releases = db.scalars(select(PolicyRelease).order_by(PolicyRelease.version)).all()
    return dict(snapshots=[live.baseline(db)] + [r.snapshot for r in releases],
                history=[dict(version=r.version, actor=r.actor, activated=r.activated_at, changes=r.changes) for r in releases])


@router.post("/preview")
def preview(data: Update, db=Depends(get_db), user=Depends(admin)):
    snapshot = parse(data)
    rows = []
    for g in live.open_cases(db):
        first = (json.loads(g.timeline_json or "[]") or [{}])[0]
        policy = live.effective(snapshot, first.get("category_id"), g.ward)
        if not policy:
            rows.append(dict(reference=g.source_id, reason="Manual classification required"))
            continue
        rows.append(dict(reference=g.source_id, before=dict(department=g.department.name, deadline=str(g.sla_deadline)),
                         department=policy["department"], deadline=str(g.sla_deadline if (g.operations or {}).get("level") else g.created_at + timedelta(days=policy["sla_days"])),
                         owner=policy["default_assignee"], missing=[f["prompt"] for f in live.pending(policy, g.policy_answers or {})]))
    return dict(snapshot=snapshot, digest=live.fingerprint(snapshot), changes=rows)


@router.post("/activate")
def activate(data: Update, db=Depends(get_db), user=Depends(admin)):
    snapshot = parse(data)
    digest = live.fingerprint(snapshot)
    if digest != data.digest:
        raise HTTPException(409, "Preview this policy before activating it")
    live.lock(db)
    previous = live.active(db) or live.baseline(db)
    if previous["version"] == data.version and live.fingerprint(previous) == digest:
        return {"version":data.version, "repeated":True}
    if previous["version"] + 1 != data.version:
        raise HTTPException(409, "Activate the next version in sequence")
    if not previous["categories"].keys() <= snapshot["categories"].keys():
        raise HTTPException(422, "A previous category is missing")
    release = PolicyRelease(version=data.version, snapshot=snapshot, actor=user.user_code, changes=[])
    db.add(release)
    db.flush()
    release.changes = live.migrate(db, snapshot)
    db.commit()
    return dict(version=data.version, affected=len(release.changes))


@router.post("/answers/{reference}")
def answers(reference: str, values: dict, db=Depends(get_db), user=Depends(require_roles("citizen"))):
    live.lock(db)
    g = _find_grievance(db, reference)
    _guard(user, g)
    if g.status == "Citizen Resolved":
        raise HTTPException(409, "This case has closed")
    history = json.loads(g.timeline_json)
    first = history[0]
    policy = live.effective(live.active(db), first.get("category_id"), g.ward)
    if not policy:
        raise HTTPException(409, "No questions pending")
    allowed = {f["field_id"]:f for f in live.pending(policy, g.policy_answers or {})}
    if not values or any(k not in allowed or not live.valid(allowed[k], v) for k,v in values.items()):
        raise HTTPException(422, "Check answers against the active policy")
    g.policy_answers = {**(g.policy_answers or {}), **values}
    first["policy_details"] = live.summary(policy, g.policy_answers)
    history.append(dict(stage="Details provided", actor="Citizen", note="Updated required policy information",
                        time=datetime.now(timezone.utc).isoformat()))
    g.timeline_json = json.dumps(history)
    from app.services.operations import sync_reply
    sync_reply(g)
    db.commit()
    return first["policy_details"]



class BeforePhoto(BaseModel):
    image: str = Field(min_length=24, max_length=4_000_030)


@router.post("/before/{reference}")
def before_photo(reference: str, data: BeforePhoto, db=Depends(get_db), user=Depends(require_roles("citizen"))):
    from app.services import attachments
    live.lock(db)
    g = _find_grievance(db, reference)
    _guard(user, g)
    history = json.loads(g.timeline_json)
    details = history[0].get("policy_details") or {}
    if g.before_photo or g.status == "Citizen Resolved" or details.get("evidence") != "before_after":
        raise HTTPException(409, "No before photo is pending")
    g.before_photo = attachments.save(data.image)
    from app.services import photo_checks
    g.operations={**(g.operations or {}),"before":photo_checks.describe(data.image,g)}
    if g.after_photo:photo_checks.assess(db,g)
    history.append(dict(stage="Evidence provided", actor="Citizen", note="Original before photo supplied after filing",
                        time=datetime.now(timezone.utc).isoformat()))
    g.timeline_json = json.dumps(history)
    from app.services.operations import sync_reply
    sync_reply(g)
    db.commit()
    return {"saved": True}
