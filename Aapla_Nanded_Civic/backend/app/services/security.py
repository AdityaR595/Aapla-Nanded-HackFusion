import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET_KEY, PREVIEW
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

try:
    import jwt as pyjwt
except ImportError:  # pragma: no cover
    pyjwt = None


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d+]", "", raw.strip())
    if not cleaned:
        return None
    if cleaned.startswith("+"):
        return cleaned
    if len(cleaned) == 10:
        return f"+91{cleaned}"
    return f"+{cleaned}"


def hash_secret(plain: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt.encode("utf-8"), 600_000)
    return f"pbkdf2_sha256$600000${salt}${dk.hex()}"


def verify_secret(plain: str, stored_hash: str | None) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        algo, iterations_s, salt, hex_digest = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt.encode("utf-8"), int(iterations_s))
        return hmac.compare_digest(dk.hex(), hex_digest)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "user_code": user.user_code,
        "username": user.username,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=JWT_EXPIRE_MINUTES)).timestamp()),
    }
    if pyjwt is not None:
        return pyjwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

    # Pure-Python HS256 fallback if PyJWT is absent
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = _b64url_encode(json.dumps(payload).encode())
    sig = hmac.new(JWT_SECRET_KEY.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest()
    return f"{header}.{body}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        if pyjwt is not None:
            return pyjwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        header_b64, body_b64, sig_b64 = token.split(".")
        expected = hmac.new(JWT_SECRET_KEY.encode(), f"{header_b64}.{body_b64}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_encode(expected), sig_b64):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(body_b64).decode())
        if payload.get("exp", 0) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc



def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if PREVIEW:
        from sqlalchemy import func
        from app.models import CivicSession
        if creds:
            digest = hashlib.sha256(creds.credentials.encode()).hexdigest()
            account = db.scalar(select(User).join(CivicSession, CivicSession.user_id==User.id).where(
                CivicSession.digest==digest, CivicSession.revoked.is_(False),
                CivicSession.expires_at > func.now(), User.auth_provider=="portal", User.is_active.is_(True)))
            if account:
                return account
        raise HTTPException(401,"Sign in to continue.")
    if creds is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    from app.services import identity
    if identity.enabled(): return identity.authenticate(db,creds.credentials)
    payload = decode_access_token(creds.credentials)
    try:
        uid = int(payload["sub"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(401, "Invalid authentication token")
    user = db.scalar(select(User).where(User.id == uid, User.is_active.is_(True)))
    if not user or (user.auth_provider == "local_preview" and not PREVIEW):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found or inactive")
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not authorized. Required: {', '.join(allowed_roles)}",
            )
        return user

    return dependency
