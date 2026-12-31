"""Loopback-only role selection for the synthetic SQLite demo."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.config import PREVIEW
from app.database import get_db
from app.models import Department, User
from app.services.bootstrap import serialize_user

router = APIRouter(prefix="/api/v1/preview", tags=["Local preview"])
ROLES = ("citizen", "officer", "worker", "admin")
DEFAULT_DEPARTMENT = "Public Works Department"


def local_only(request: Request):
    if not PREVIEW or not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(404, "Not found")


def select_role(db, role, department_id=None):
    if role not in ROLES:
        raise HTTPException(404, "Unknown role")
    department = None
    if role in ("officer", "worker"):
        department = (db.get(Department, department_id) if department_id is not None else
                      db.scalar(select(Department).where(Department.name == DEFAULT_DEPARTMENT)))
        if department is None:
            raise HTTPException(404, "Unknown department")
    roles = ("officer", "worker") if department else (role,)
    suffix = f"-{department.id}" if department and department.name != DEFAULT_DEPARTMENT else ""
    for selected in roles:
        code = f"PREVIEW-{selected.upper()}{suffix}"
        db.execute(insert(User).values(
            user_code=code, username=code.lower(), full_name=f"Preview {selected.title()}",
            role=selected, department_name=department.name if department else None,
            auth_provider="local_preview", language="en",
        ).on_conflict_do_nothing(index_elements=["user_code"]))
    db.commit()
    user = db.scalar(select(User).where(
        User.user_code == f"PREVIEW-{role.upper()}{suffix}", User.auth_provider == "local_preview",
        User.is_active.is_(True),
    ))
    if user is None:
        raise HTTPException(404, "Preview role is unavailable")
    return user


class PreviewSelection(BaseModel):
    role: str
    department_id: int | None = None


@router.get("/status", dependencies=[Depends(local_only)])
def status():
    return {"enabled": True}


@router.post("/enter", dependencies=[Depends(local_only)])
def enter(selection: PreviewSelection, db: Session = Depends(get_db)):
    return {"user": serialize_user(select_role(db, selection.role, selection.department_id))}
