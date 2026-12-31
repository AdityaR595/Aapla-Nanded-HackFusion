"""Read-only mock API. Mounted only in development; no outbound actions."""
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import CivicDepartment, CivicJurisdiction, CategoryPolicy, DatasetManifest, HistoricalCase, User
from app.services.security import require_roles
from app.services.civic_data import SOURCE, category_metadata, policy_record, resolve_policy
from app.policies.safety import redact_pii

router = APIRouter(prefix="/api/v1/knowledge", tags=["Synthetic Data & Policy"])
staff = require_roles("admin", "officer")


def loaded(db):
    manifest = db.get(DatasetManifest, 1)
    if not manifest:
        raise HTTPException(503, "No validated synthetic dataset imported")
    return manifest


@router.get("/summary")
def summary(_user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    manifest = loaded(db)
    count = lambda model: db.scalar(select(func.count()).select_from(model))
    protected = db.scalar(select(func.count()).select_from(HistoricalCase).where(HistoricalCase.sensitive | HistoricalCase.identity_hiding))
    completed = db.scalar(select(func.count()).select_from(HistoricalCase).where(HistoricalCase.resolution_date.is_not(None)))
    return dict(source=SOURCE, fingerprint=manifest.fingerprint, file_hashes=json.loads(manifest.file_hashes),
                categories=count(CategoryPolicy), departments=count(CivicDepartment), historical_cases=count(HistoricalCase),
                talukas=db.scalar(select(func.count(func.distinct(CivicJurisdiction.taluka_key)))),
                protected_cases=protected, completed_cases=completed,
                unresolved_cases=count(HistoricalCase) - completed, imported_at=manifest.imported_at,
                notice="Synthetic reference data only; not a live government record.")


@router.get("/categories")
def categories(_user: User = Depends(staff), db: Session = Depends(get_db)):
    loaded(db)
    rows = db.scalars(select(CategoryPolicy).order_by(CategoryPolicy.category_id)).all()
    return dict(source=SOURCE, categories=[category_metadata(db, row) for row in rows])


@router.get("/categories/{category_id}")
def category(category_id: str, _user: User = Depends(staff), db: Session = Depends(get_db)):
    loaded(db)
    row = policy_record(db, category_id)
    if row is None:
        raise HTTPException(404, "Unknown category")
    return category_metadata(db, row)


@router.get("/departments")
def departments(_user: User = Depends(staff), db: Session = Depends(get_db)):
    loaded(db)
    rows = db.scalars(select(CivicDepartment).order_by(CivicDepartment.department_id)).all()
    return dict(source=SOURCE, departments=[
        dict(department_id=d.department_id, department_name=d.department_name, service_scope=d.service_scope,
             jurisdiction_type=d.jurisdiction_type,
             talukas=list(db.scalars(select(CivicJurisdiction.taluka).where(CivicJurisdiction.department_id == d.department_id).order_by(CivicJurisdiction.taluka))),
             mock_webhook_id=d.mock_webhook_id, is_real_contact=False) for d in rows])


class PolicyRequest(BaseModel):
    category_id: str | None = Field(None, max_length=32)
    taluka: str | None = Field(None, max_length=100)
    confidence: float | None = Field(None, ge=0, le=1, allow_inf_nan=False)
    sensitive: bool = False
    injection_flagged: bool = False


@router.post("/policy/evaluate")
def evaluate(payload: PolicyRequest, _user: User = Depends(staff), db: Session = Depends(get_db)):
    loaded(db)
    return resolve_policy(db, payload.category_id, payload.taluka, payload.confidence, payload.sensitive, payload.injection_flagged)


@router.get("/history")
def history(category_id: str | None = Query(None, max_length=32), department_id: str | None = Query(None, max_length=32),
            offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100),
            user: User = Depends(staff), db: Session = Depends(get_db)):
    loaded(db)
    stmt = select(HistoricalCase).join(CategoryPolicy, CategoryPolicy.category_id == HistoricalCase.category_id).where(
        HistoricalCase.sensitive.is_(False), HistoricalCase.identity_hiding.is_(False),
        CategoryPolicy.sensitive.is_(False), CategoryPolicy.identity_hiding.is_(False))
    if user.role == "officer":
        stmt = stmt.join(CivicDepartment, CivicDepartment.department_id == HistoricalCase.department_id).where(
            CivicDepartment.department_name == user.department_name)
    if category_id:
        stmt = stmt.where(HistoricalCase.category_id == category_id.strip().upper())
    if department_id:
        stmt = stmt.where(HistoricalCase.department_id == department_id.strip().upper())
    rows = db.scalars(stmt.order_by(HistoricalCase.grievance_id).offset(offset).limit(limit + 1)).all()
    return dict(source=SOURCE, offset=offset, limit=limit, has_more=len(rows)>limit,
                cases=[dict(grievance_id=h.grievance_id, category_id=h.category_id, department_id=h.department_id,
                            complaint_text=redact_pii(h.complaint_text), taluka=h.taluka, locality=h.locality,
                            submission_date=h.submission_date, resolution_date=h.resolution_date,
                            status=h.status, resolution_text=redact_pii(h.resolution_text), sla_days=h.sla_days,
                            resolution_actor=h.resolution_actor,
                            duration_days=(h.resolution_date-h.submission_date).days if h.resolution_date else None)
                       for h in rows[:limit]])
