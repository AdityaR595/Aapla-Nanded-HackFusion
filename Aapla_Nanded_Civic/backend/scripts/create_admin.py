"""Authorized district operator only. Usage: python -m scripts.create_admin USERNAME MOBILE"""
import sys,secrets,getpass,re
from sqlalchemy import select
from app.database import get_session_factory
from app.models import User
from app.services.bootstrap import init_and_seed_db
from app.services.security import hash_secret,normalize_phone
from app.services import identity
from app import config
if config.OTP_TEST_MODE:sys.exit("Staff provisioning is disabled in citizen-only OTP test mode.")
if len(sys.argv)!=3:sys.exit(__doc__)
username=sys.argv[1].lower();phone=normalize_phone(sys.argv[2])
if not re.fullmatch(r"[a-z0-9_.-]{3,60}",username) or not re.fullmatch(r"\+91[6-9]\d{9}",phone or ""):sys.exit("Invalid username or mobile")
init_and_seed_db()
with get_session_factory()() as db:
    if db.scalar(select(User).where((User.username==username)|(User.phone==phone))):sys.exit("Account already exists; use approved recovery process.")
    user=User(user_code="ADM-"+secrets.token_hex(4).upper(),username=username,full_name="Administrator",phone=phone,role="admin")
    if identity.enabled():
        ref=input("District appointment/access approval reference: ").strip()
        if not ref or len(ref)>160:sys.exit("Approval reference required.")
        user.approval_reference=ref;user.can_review_sensitive=True
        code=identity.invite(user)
    else:
        pw=getpass.getpass("Password (12+ chars): ")
        if len(pw)<12:sys.exit("Too short")
        user.password_hash=hash_secret(pw);code=None
    db.add(user);db.flush()
    if code:identity.audit(db,user,"District operator created pending administrator","DISTRICT_OPERATOR")
    db.commit()
if code:print("Pending administrator; securely deliver single-use 24-hour invitation:",code)
else:print("Admin created")
