"""Public aggregate counts, citizen rights and district document adapter."""
import os
from typing import Literal
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func, case
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AiAuditLog, Department, Grievance, User
from app.services.bootstrap import serialize_grievance, serialize_user
from app.services.security import require_roles
from app.config import DEV,APPROVED_JURISDICTIONS
from app.services import public_resources,store
from fastapi.responses import Response

router = APIRouter(prefix="/api/v1")
citizen = require_roles("citizen")


@router.get("/public/summary")
def summary(db: Session = Depends(get_db)):
    counts = select(Department.name, func.count(Grievance.id),
                    func.sum(case((Grievance.status == "Citizen Resolved", 1), else_=0))
                    ).join(Grievance, Grievance.department_id == Department.id).where(
                        Grievance.is_sensitive.is_(False)).group_by(Department.name)
    return [{"department": name, "resolved": resolved, "open": total - resolved}
            for name, total, resolved in db.execute(counts)]


class Consent(BaseModel):
    purpose: Literal["registration", "filing"]
    language: Literal["mr", "hi", "en"]
    version: Literal["1"]


@router.post("/privacy/consent")
def consent(body: Consent, user: User = Depends(citizen), db: Session = Depends(get_db)):
    from app.routes.grievances import _log_audit
    _log_audit(db, user.user_code, "DPDP", body.model_dump_json(), "Accepted", user.user_code)
    db.commit()
    return {"accepted": True}


@router.get("/privacy/export")
def export(user: User = Depends(citizen), db: Session = Depends(get_db)):
    items = db.scalars(select(Grievance).where(Grievance.citizen_id == user.id))
    records = db.scalars(select(AiAuditLog).where(AiAuditLog.agent == "DPDP",
                                                   AiAuditLog.actor == user.user_code))
    return {"profile": serialize_user(user), "grievances": [serialize_grievance(g) for g in items],
            "consents": [{"notice": r.decision, "date": r.created_at} for r in records]}


@router.get("/auth/digilocker/documents")
def documents(user: User = Depends(citizen)):
    url = os.getenv("DISTRICT_DOCUMENT_URL", "")
    key = os.getenv("DISTRICT_DOCUMENT_KEY")
    if not user.digilocker_verified or not user.digilocker_id:
        raise HTTPException(403, "Verified DigiLocker session required")
    if not key or not url.startswith("https://"):
        raise HTTPException(503, "District document gateway unavailable")
    try:
        r = httpx.post(url, json={"subject": user.digilocker_id},
                       headers={"Authorization": f"Bearer {key}"}, timeout=10)
        r.raise_for_status()
        data = r.json()
        if data["subject"] != user.digilocker_id:
            raise ValueError()
        return {"documents": [{"id": str(d["id"]), "name": str(d["name"]), "verified": True}
                              for d in data["documents"] if d["verified"] is True]}
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(502, "Document verification failed")

@router.get("/public/config")
def config(db: Session = Depends(get_db)):
    return {"departments":[{"id":d.id,"name":d.name,"slaHours":d.sla_hours} for d in db.scalars(select(Department).order_by(Department.name))],"jurisdictions":APPROVED_JURISDICTIONS,"development":DEV,"map_provider_configured":bool(public_resources.map_template())}

@router.get("/public/hotspots")
def hotspots(db: Session = Depends(get_db)):
    # Aggregate in SQL, suppress small cells; production needs three distinct owners.
    lat=func.round(Grievance.latitude*100);lng=func.round(Grievance.longitude*100)
    count=func.count(Grievance.id)
    stmt=select(lat,lng,count).where(Grievance.is_sensitive.is_(False),Grievance.status!="Citizen Resolved",
        Grievance.latitude.between(-90,90),Grievance.longitude.between(-180,180)).group_by(lat,lng)
    stmt=stmt.having(count>=3 if DEV else func.count(func.distinct(Grievance.citizen_id))>=3).order_by(count.desc()).limit(3000)
    return {"items":[{"id":f"area-{a/100:.2f}-{b/100:.2f}","lat":a/100,"lng":b/100,"linkedCount":n,
        "title":f"{n} open reports in approximate area","status":"Open reports","priority":"Medium",
        "department":"Aggregated public reports","ward":"Approximate area","isSensitive":False} for a,b,n in db.execute(stmt)]}

@router.get("/public/directory")
def public_directory():
    return public_resources.directory()

@router.get("/public/tiles/{z}/{x}/{y}.png",dependencies=[Depends(store.limiter("tiles",300,60))])
def map_tile(z:int,x:int,y:int):
    data,cache=public_resources.tile(z,x,y)
    return Response(data,media_type="image/png",headers={"Cache-Control":cache})
