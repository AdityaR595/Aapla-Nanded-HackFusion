"""Password accounts for the self-contained municipal installation."""
import hashlib
import re
import secrets
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update, func
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models import User, Department, CivicSession
from app.models.policy import PolicyRelease
from app.services import live_policy as policy, store
from app.services.bootstrap import serialize_user
from app.services.security import (bearer_scheme, get_current_user, hash_secret,
                                   normalize_phone, require_roles, verify_secret)

router = APIRouter(prefix="/api/v1/auth")
pending = {"officer":"PENDING_ADMIN_APPROVAL", "worker":"PENDING_OFFICER_APPROVAL"}
approver = require_roles("admin","officer")


def initialize(db):
    if not db.scalar(select(User.id).limit(1)) and not policy.active(db):
        # Match the installed V4 policy on a new database only.
        for version in (2,3,4):
            snapshot = policy.validate(version, policy.ROOT / f"V{version}")
            db.add(PolicyRelease(version=version, snapshot=snapshot, actor="installation", changes=[]))
            policy.migrate(db, snapshot)
            db.flush()
    if not db.scalar(select(User.id).where(User.user_code=="admin")):
        db.add(User(username="admin", user_code="admin", full_name="Administrator",
                    role="admin", password_hash=hash_secret("admin"), auth_provider="portal",
                    approval_reference="APPROVED"))


def departments(db):
    snapshot = policy.active(db) or policy.baseline(db)
    codes = {v["name"]:k for k,v in snapshot["departments"].items()}
    return [dict(id=d.id, name=d.name, code=codes.get(d.name,f"L{d.id:03}"),
                 trade=f"Field Worker · {d.name}")
            for d in db.scalars(select(Department).order_by(Department.name))]


@router.get("/departments")
def options(db=Depends(get_db)):
    return {"departments": departments(db)}


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Registration(Form):
    role: Literal["citizen","officer","worker"]
    name: str = Field(min_length=1,max_length=150)
    contact: str = Field(max_length=180)
    password: str = Field(default="",max_length=128)
    ward: str = Field(default="",max_length=150)
    department_id: int | None = None


class Login(Form):
    identifier: str = Field(max_length=180)
    password: str = Field(min_length=1,max_length=128)


class Reset(Login):
    contact: str = Field(max_length=180)


class Change(Form):
    current: str = Field(max_length=128)
    password: str = Field(min_length=1,max_length=128)


def contact(value):
    value=value.strip().lower()
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",value):
        return ("email",value)
    if re.fullmatch(r"[+0-9 ()-]+",value):
        phone=normalize_phone(value)
        if phone and re.fullmatch(r"\+[1-9]\d{9,14}",phone):
            return ("phone",phone)
    raise HTTPException(422,"Enter a valid phone number or email.")


def profile(user):
    return {**serialize_user(user),"initial": user.role in pending and user.access_version==0}


def issue(db,user):
    token=secrets.token_urlsafe(40)
    db.add(CivicSession(digest=hashlib.sha256(token.encode()).hexdigest(),user_id=user.id,
                        expires_at=datetime.max.replace(tzinfo=timezone.utc),mfa=False))
    db.commit()
    return {"access_token":token,"user":profile(user)}


@router.post("/register",dependencies=[Depends(store.limiter("register",20,600))])
def register(data:Registration,db=Depends(get_db)):
    field,value=contact(data.contact)
    citizen=data.role=="citizen"
    dept=None if citizen else db.get(Department,data.department_id or 0)
    if not data.name.strip() or (citizen and (not data.ward.strip() or not data.password.strip())) or (not citizen and not dept):
        raise HTTPException(422,"Complete all required fields.")
    code=("CIT-" if citizen else "REQ-")+secrets.token_hex(7).upper()
    user=User(user_code=code,username=code,role=data.role,auth_provider="portal",
              full_name=data.name.strip(),ward=data.ward.strip() if citizen else None,
              department_name=dept.name if dept else None,is_active=citizen,
              approval_reference="APPROVED" if citizen else pending[data.role],
              password_hash=hash_secret(data.password) if citizen else None,**{field:value})
    db.add(user)
    try:
        db.flush()
        if citizen:
            return issue(db,user)
        db.commit()
        return {"status":user.approval_reference}
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"This phone number or email is already registered.")


@router.post("/login",dependencies=[Depends(store.limiter("login",20))])
def login(data:Login,db=Depends(get_db)):
    key=data.identifier.strip()
    if "@" in key or re.fullmatch(r"[+0-9 ()-]+",key):
        field,value=contact(key)
        match=getattr(User,field)==value
    else:
        match=func.lower(User.user_code)==key.lower()
    user=db.scalar(select(User).where(match,User.auth_provider=="portal"))
    if user and user.approval_reference in pending.values():
        raise HTTPException(403,"Waiting for administrator approval." if user.role=="officer" else "Waiting for department officer approval.")
    if not user or not user.is_active or not verify_secret(data.password,user.password_hash):
        raise HTTPException(401,"Invalid sign-in details or inactive account.")
    return issue(db,user)


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"user":profile(user)}


@router.post("/logout")
def logout(creds=Depends(bearer_scheme),db=Depends(get_db)):
    if creds:
        db.execute(update(CivicSession).where(CivicSession.digest==hashlib.sha256(creds.credentials.encode()).hexdigest()).values(revoked=True))
        db.commit()
    return {"ok":True}


def waiting(user):
    role="officer" if user.role=="admin" else "worker"
    query=select(User).where(User.role==role,User.approval_reference==pending[role],User.is_active.is_(False))
    return query if role=="officer" else query.where(User.department_name==user.department_name)


@router.get("/invitations")
def queue(user=Depends(approver),db=Depends(get_db)):
    return [{"id":u.id,"name":u.full_name,"contact":u.email or u.phone,"department":u.department_name}
            for u in db.scalars(waiting(user).order_by(User.id))]


@router.post("/invitations/{uid}/{decision}")
def decide(uid:int,decision:Literal["accept","reject"],user=Depends(approver),db=Depends(get_db)):
    target=db.scalar(waiting(user).where(User.id==uid).with_for_update())
    if not target:
        raise HTTPException(404,"Request no longer available.")
    approved=decision=="accept"
    values={"approval_reference":"APPROVED" if approved else "REJECTED"}
    if approved:
        code=next(d["code"] for d in departments(db) if d["name"]==target.department_name)
        prefix="OFF" if target.role=="officer" else "WRK"
        number=(100 if prefix=="OFF" else 200)+1+db.scalar(select(func.count(User.id)).where(User.role==target.role,User.department_name==target.department_name,User.approval_reference=="APPROVED"))
        identifier=f"{prefix}-{code}-{number}"
        values.update(username=identifier,user_code=identifier,password_hash=hash_secret("default"),is_active=True)
    try:
        result=db.execute(update(User).where(User.id==uid,User.approval_reference==pending[target.role]).values(**values))
        if result.rowcount!=1:
            raise HTTPException(409,"Request already processed.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Another approval finished first. Retry this approval.")
    return dict(id=identifier,password="default",department=target.department_name,role=target.role) if approved else {"rejected":True}


def replace(db,user,password):
    if not password.strip() or (user.role in pending and password=="default"):
        raise HTTPException(422,"Choose a new personal password.")
    user.password_hash=hash_secret(password)
    user.access_version+=1
    db.execute(update(CivicSession).where(CivicSession.user_id==user.id).values(revoked=True))


@router.post("/change",dependencies=[Depends(store.limiter("change",10))])
def change(data:Change,user=Depends(get_current_user),db=Depends(get_db)):
    if not verify_secret(data.current,user.password_hash):
        raise HTTPException(403,"Incorrect current password.")
    replace(db,user,data.password)
    return issue(db,user)


@router.post("/forgot",dependencies=[Depends(store.limiter("forgot",5,300))])
def reset(data:Reset,db=Depends(get_db)):
    field,value=contact(data.contact)
    user=db.scalar(select(User).where(func.lower(User.user_code)==data.identifier.strip().lower(),
                   User.auth_provider=="portal",User.is_active.is_(True),getattr(User,field)==value))
    if not user:
        raise HTTPException(403,"User ID and registered contact do not match.")
    replace(db,user,data.password)
    db.commit()
    return {"ok":True}
