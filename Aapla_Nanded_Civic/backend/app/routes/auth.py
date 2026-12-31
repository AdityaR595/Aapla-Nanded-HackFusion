import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Department
from sqlalchemy.exc import IntegrityError
from urllib.parse import urlencode
from fastapi.responses import RedirectResponse
from app.config import DIGILOCKER_MODE, DIGILOCKER_REDIRECT_URI, APPROVED_JURISDICTIONS
from app.services import digilocker
from app.services import otp, store, identity
from app import config
from app.models import CivicSession
from app.services.security import bearer_scheme
from sqlalchemy import update
from fastapi import Request
from app.schemas.auth import (
    CitizenRegisterRequest,
    OtpSendRequest, PhoneRegisterRequest,
    DigiLockerCallbackRequest,
    PasswordLoginRequest,
    StaffProvisionRequest, StaffReinviteRequest,
    OtpChallengeRequest,
)
from app.services.bootstrap import serialize_user
from app.services.security import (
    create_access_token,
    get_current_user,
    hash_secret,
    normalize_phone,
    require_roles,
    verify_secret,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & RBAC"])


def _next_user_code(db, prefix):
    return f"{prefix}-{secrets.token_hex(5).upper()}"


def _session(user):
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": serialize_user(user)}


def _phone(raw, *, citizen=True):
    # Accept conventional formatting, not arbitrary text stripped into a number.
    if not raw or not re.fullmatch(r"[+0-9 ()-]+", raw):
        raise HTTPException(400, "Enter a valid mobile number.")
    return identity.require_phone(normalize_phone(raw), citizen=citizen)


def _taken(db, username, email, phone):
    f = [User.username == username, User.phone == phone] + ([User.email == email] if email else [])
    return db.scalar(select(User.id).where(or_(*f)))


@router.post("/register", status_code=202, dependencies=[Depends(store.limiter("register", 10, 600))])
def register_citizen(payload: CitizenRegisterRequest, db: Session = Depends(get_db)):
    username, phone = payload.username.strip().lower(), _phone(payload.phone)
    email = payload.email.strip().lower() if payload.email else None
    if not re.fullmatch(r"[a-z0-9_.-]{3,60}", username):
        raise HTTPException(400, "Invalid username.")
    if _taken(db, username, email, phone):
        raise HTTPException(409, "Username, email or phone is already registered.")
    new = {"username": username, "full_name": payload.full_name.strip(), "email": email, "phone": phone,
           "password_hash": hash_secret(payload.password), "ward": payload.ward, "language": payload.language}
    if identity.enabled():
        if not payload.full_name.strip() or (APPROVED_JURISDICTIONS and payload.ward not in APPROVED_JURISDICTIONS):raise HTTPException(422,"Provide your name and approved district locality.")
        new["adult_attested_at"]=identity.adult(payload.date_of_birth).isoformat()
        return identity.start(phone,{"new":new},create=True)
    return otp.challenge(phone, {"new": new})


@router.post("/login", dependencies=[Depends(store.limiter("login", 20))])
def login_with_password(payload: PasswordLoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    store.limit("loginid:"+identity.private_key(ident), 10, 900)
    f = [User.username == ident, User.user_code == ident.upper(), User.email == ident]
    if re.fullmatch(r"[+\d\s-]{10,}", ident):
        f.append(User.phone == normalize_phone(ident))
    user = db.scalar(select(User).where(or_(*f)))
    if identity.enabled() and user and not user.is_active and user.role in ("officer","worker","admin") and payload.expected_role==user.role:
        invite_digest=identity.digest(payload.invitation_code or "")
        if not identity.valid_invite(user,invite_digest) or len(payload.password)<12 or not user.phone:
            raise HTTPException(401,"Invalid credentials or invitation.")
        identity.require_phone(user.phone, citizen=False)
        return identity.start(user.phone,{"uid":user.id,"access_version":user.access_version,"invite_digest":invite_digest,"password_hash":hash_secret(payload.password)},create=True)
    if not user or not user.is_active or not verify_secret(payload.password, user.password_hash) or not user.phone:
        raise HTTPException(401, "Invalid credentials.")
    if payload.expected_role == "citizen" and user.role != "citizen" or payload.expected_role == "staff" and user.role == "citizen":
        raise HTTPException(401, "Invalid credentials.")
    if payload.expected_role not in (None, "staff", user.role):
        raise HTTPException(401, "Invalid credentials.")
    if identity.enabled():
        identity.require_phone(user.phone, citizen=user.role=="citizen")
        if user.role!="citizen" and not user.provider_subject: raise HTTPException(403,"Staff must be re-invited.")
        proof={"uid":user.id,"access_version":user.access_version,"password_proof":True}
        if user.role=="citizen" and not user.adult_attested_at: proof["adult_attested_at"]=identity.adult(payload.date_of_birth).isoformat()
        return identity.start(user.phone,proof,create=not bool(user.provider_subject))
    return otp.challenge(user.phone, {"uid": user.id})


@router.post("/phone-login", dependencies=[Depends(store.limiter("login", 20))])
def phone_login(payload: OtpSendRequest, db: Session = Depends(get_db)):
    if payload.expected_role != "citizen":
        raise HTTPException(403, "Staff must sign in with password and OTP.")
    phone = _phone(payload.phone)
    user = db.scalar(select(User).where(User.phone == phone, User.role == "citizen", User.is_active.is_(True)))
    if not user:
        raise HTTPException(401, "Citizen account unavailable.")
    if identity.enabled():
        if not user.provider_subject or not user.adult_attested_at: raise HTTPException(403,"Sign in with your existing password to migrate.")
        return identity.start(phone,{"uid":user.id,"access_version":user.access_version})
    return otp.challenge(phone, {"uid": user.id})

@router.post("/phone-register", status_code=202, dependencies=[Depends(store.limiter("register", 10, 600))])
def phone_register(payload: PhoneRegisterRequest, db: Session = Depends(get_db)):
    return register_citizen(CitizenRegisterRequest(**payload.model_dump(), password=secrets.token_urlsafe(32)), db)

@router.post("/login/verify", dependencies=[Depends(store.limiter("verify", 30))])
def verify_login(payload: OtpChallengeRequest, db: Session = Depends(get_db)):
    if identity.enabled():
        try: return identity.finish_otp(db,payload.challenge_id,payload.otp)
        except IntegrityError:
            db.rollback(); raise HTTPException(409,"Account binding conflict.")
    data = otp.redeem(payload.challenge_id, payload.otp)
    if "new" in data:
        new = data["new"]
        if _taken(db, new["username"], new["email"], new["phone"]):
            raise HTTPException(409, "Account already exists.")
        user = User(user_code=_next_user_code(db, "CIT"), role="citizen", **new)
        db.add(user)
        from app.routes.grievances import _log_audit
        import json
        _log_audit(db, user.user_code, "DPDP", json.dumps({"purpose":"registration", "language":user.language, "version":"1"}), "Accepted", user.user_code)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Account already exists.")
        db.refresh(user)
    else:
        user = db.get(User, data["uid"])
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable.")
    return _session(user)


@router.get("/digilocker/login", dependencies=[Depends(store.limiter("dl", 20))])
def digilocker_login():
    if identity.enabled(): raise HTTPException(404,"Government federation not enabled.")
    return digilocker.login_url()


@router.get("/digilocker/sandbox-authorize", dependencies=[Depends(store.limiter("dlsb", 20))])
def digilocker_sandbox(state: str, code_challenge: str):
    if DIGILOCKER_MODE != "sandbox":
        raise HTTPException(404, "Not found.")
    query = urlencode({"code": digilocker.sandbox_code(code_challenge), "state": state})
    return RedirectResponse(f"{DIGILOCKER_REDIRECT_URI}?{query}")


@router.post("/digilocker/callback", dependencies=[Depends(store.limiter("dlcb", 20))])
def digilocker_callback(payload: DigiLockerCallbackRequest, db: Session = Depends(get_db)):
    """Citizens only, matched by DigiLocker ID alone. Never links by phone or email."""
    if identity.enabled(): raise HTTPException(404,"Government federation not enabled.")
    profile = digilocker.exchange(payload.code, payload.state)
    user = db.scalar(select(User).where(User.digilocker_id == profile["digilockerid"]))
    if user and (user.role != "citizen" or not user.is_active):
        raise HTTPException(403, "Use username, password and OTP for this account.")
    if not user:
        user = User(user_code=_next_user_code(db, "CIT"), username=f"dl_{secrets.token_hex(6)}", role="citizen",
                    full_name=(profile.get("name") or "Citizen")[:150], auth_provider="digilocker",
                    digilocker_id=profile["digilockerid"], digilocker_verified=DIGILOCKER_MODE != "sandbox")
        db.add(user)
        db.commit()
        db.refresh(user)
    return _session(user)


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {"user": serialize_user(user)}


@router.get("/directory")
def list_users_directory(
    _user: User = Depends(require_roles("admin", "officer")),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.role.in_(["officer","worker"]) if _user.role == "admin" else
                             ((User.role == "worker") & (User.department_name == _user.department_name) & User.is_active.is_(True)))
    if identity.enabled() and _user.role=="officer": stmt=stmt.where(User.jurisdiction==_user.jurisdiction)
    if config.PREVIEW: stmt=stmt.where(User.approval_reference=="APPROVED")
    users = db.scalars(stmt.order_by(User.id.asc())).all()
    return {"users": [{"id": u.id, "name": u.full_name, "username": u.username, "user_code": u.user_code,
                       "role": u.role, "department": u.department_name, "ward": u.ward, "isActive": u.is_active, "jurisdiction":u.jurisdiction,"pendingInvitation":bool(u.invite_digest),"canReviewSensitive":u.can_review_sensitive}
                      for u in users]}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def provision_staff(
    payload: StaffProvisionRequest,
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    username = payload.username.strip().lower()
    email = payload.email.strip().lower()
    phone = _phone(payload.phone, citizen=False)
    if not re.fullmatch(r"[a-z0-9_.-]{3,60}", username):
        raise HTTPException(400, "Invalid username.")
    if not db.scalar(select(Department.id).where(Department.name == payload.department_name)):
        raise HTTPException(422, "Unknown department.")

    if db.scalar(select(User).where(or_(User.username == username, User.email == email, User.phone == phone))):
        raise HTTPException(status_code=409, detail="Username, email, or phone already exists.")

    if identity.enabled():
        if payload.jurisdiction not in APPROVED_JURISDICTIONS or not payload.approval_reference or payload.role=="worker" and payload.can_review_sensitive:
            raise HTTPException(422,"Approved jurisdiction and reference required; workers cannot review sensitive cases.")
    elif not payload.password: raise HTTPException(422,"Password required.")
    prefix = "OFF" if payload.role == "officer" else "WRK"
    staff = User(
        user_code=_next_user_code(db, prefix),
        username=username,
        full_name=payload.full_name.strip(),
        email=email,
        phone=phone,
        password_hash=hash_secret(payload.password) if not identity.enabled() else None,
        role=payload.role,
        department_name=payload.department_name,
        ward=payload.ward,
        language="en",
        auth_provider="admin_provisioned",
    )
    code=None
    if identity.enabled():
        staff.jurisdiction=payload.jurisdiction.strip();staff.approval_reference=payload.approval_reference.strip();staff.can_review_sensitive=payload.can_review_sensitive
        if not staff.jurisdiction or not staff.approval_reference: raise HTTPException(422,"Jurisdiction and approval reference required.")
        code=identity.invite(staff)
    db.add(staff)
    db.flush()
    if identity.enabled(): identity.audit(db,staff,"Staff access approved; invitation issued",_admin.user_code)
    db.commit()
    db.refresh(staff)
    return {"staff": serialize_user(staff), "invitation_code":code}

@router.post("/staff/{staff_id}/disable")
def disable_staff(staff_id: int, admin: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    staff = db.scalar(select(User).where(User.id==staff_id).with_for_update())
    if not staff or staff.role not in ("officer","worker"):
        raise HTTPException(404, "Staff account unavailable")
    staff.is_active = False
    staff.access_version+=1
    staff.invite_digest=None;staff.invite_expires_at=None
    db.execute(update(CivicSession).where(CivicSession.user_id==staff.id).values(revoked=True))
    from app.routes.grievances import _log_audit
    _log_audit(db, "ACCESS", "Staff access", "Disabled " + staff.user_code, "Authorized by administrator", admin.user_code)
    db.commit()
    return {"disabled": True}

@router.get("/capabilities")
def capabilities():
    return {"provider": "supabase" if identity.enabled() else "legacy", "staff_mfa":identity.enabled(),"government_federation":not identity.enabled(),"jurisdictions":APPROVED_JURISDICTIONS,
            "otp_test_mode":config.OTP_TEST_MODE, "otp_test_phone":config.OTP_TEST_PHONE if config.OTP_TEST_MODE else None}

@router.post("/mfa/verify",dependencies=[Depends(store.limiter("mfa",30))])
def mfa_verify(payload:OtpChallengeRequest,db:Session=Depends(get_db)):
    if not identity.enabled(): raise HTTPException(404,"MFA unavailable.")
    try: return identity.finish_mfa(db,payload.challenge_id,payload.otp)
    except IntegrityError:
        db.rollback();raise HTTPException(409,"Account binding conflict.")

@router.post("/logout")
def logout(creds=Depends(bearer_scheme),db:Session=Depends(get_db)):
    if identity.enabled() and creds:
        row=db.get(CivicSession,identity.digest(creds.credentials))
        if row:
            row.revoked=True;db.commit()
    return {"logged_out":True}

@router.post("/staff/{staff_id}/reinvite")
def reinvite(staff_id:int,payload:StaffReinviteRequest,admin:User=Depends(require_roles("admin")),db:Session=Depends(get_db)):
    if not identity.enabled():raise HTTPException(404,"Invitations unavailable.")
    staff=db.scalar(select(User).where(User.id==staff_id).with_for_update())
    if not staff or staff.role not in ("officer","worker") or staff.is_active and staff.provider_subject:
        raise HTTPException(409,"Disable active staff before re-inviting.")
    if payload.jurisdiction not in APPROVED_JURISDICTIONS or not payload.approval_reference.strip() or staff.role=="worker" and payload.can_review_sensitive:
        raise HTTPException(422,"Approved jurisdiction and reference required.")
    if not db.scalar(select(Department.id).where(Department.name==payload.department_name)):raise HTTPException(422,"Unknown department.")
    staff.department_name=payload.department_name;staff.jurisdiction=payload.jurisdiction;staff.approval_reference=payload.approval_reference
    staff.can_review_sensitive=payload.can_review_sensitive
    code=identity.invite(staff)
    db.execute(update(CivicSession).where(CivicSession.user_id==staff.id).values(revoked=True))
    identity.audit(db,staff,"Staff re-invited",admin.user_code);db.commit()
    return {"staff":serialize_user(staff),"invitation_code":code}
