"""Server-mediated Supabase Auth. Provider tokens never go to the browser."""
import base64,hashlib,hmac,json,re,secrets,time,uuid
from datetime import date,datetime,timedelta,timezone
import httpx
import jwt
from cryptography.fernet import Fernet,InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from app import config
from app.models import User,CivicSession
from app.services import store
from app.services.bootstrap import serialize_user

def now(): return datetime.now(timezone.utc)
def aware(t): return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
def digest(v): return hashlib.sha256(v.encode()).hexdigest()
def private_key(v): return hmac.new(config.JWT_SECRET_KEY.encode(),v.encode(),hashlib.sha256).hexdigest()
def issuer():return config.SUPABASE_URL+"/auth/v1"
def enabled(): return config.AUTH_PROVIDER=="supabase"
def phone_allowed(phone, *, citizen=True):
    # Test mode never contacts real recipients or grants staff access.
    if config.OTP_TEST_MODE:
        return config.DEV and not config.PREVIEW and enabled() and config.SMS_DELIVERY == "supabase_native" and citizen and phone == config.OTP_TEST_PHONE
    return bool(re.fullmatch(r"\+91[6-9][0-9]{9}", phone or ""))

def require_phone(phone, *, citizen=True):
    if not phone_allowed(phone, citizen=citizen):
        if config.OTP_TEST_MODE:
            raise HTTPException(403 if not citizen else 400, "Local OTP test mode permits only the reserved citizen test number; no staff or real SMS.")
        raise HTTPException(400, "Enter a valid Indian mobile number.")
    return phone

def adult(dob):
    today=date.today()
    if not dob or dob>today or today.year-dob.year-((today.month,today.day)<(dob.month,dob.day))<18:
        raise HTTPException(422,"You must attest that you are at least 18 years old.")
    return now()

def call(method,path,body=None,token=None):
    headers={"apikey":config.SUPABASE_PUBLISHABLE_KEY}
    if token: headers["Authorization"]="Bearer "+token
    try:
        r=httpx.request(method,config.SUPABASE_URL+"/auth/v1"+path,json=body,headers=headers,timeout=12,follow_redirects=False)
    except httpx.HTTPError as e:
        raise HTTPException(503,"Identity provider unavailable.") from e
    if r.status_code==429: raise HTTPException(429,"Too many identity requests. Try later.")
    if r.status_code>=500: raise HTTPException(503,"Identity provider unavailable.")
    if not r.is_success:
        try:
            error_code = r.json().get("error_code")
        except (ValueError, AttributeError):
            error_code = None
        if path == "/otp":
            if error_code in ("phone_provider_disabled", "sms_send_failed", "hook_timeout", "hook_timeout_after_retry") or config.OTP_TEST_MODE and error_code not in ("over_sms_send_rate_limit", "over_request_rate_limit"):
                raise HTTPException(503,"OTP provider could not issue a code. Check Supabase phone/test OTP or SMS configuration.")
            if error_code in ("over_sms_send_rate_limit", "over_request_rate_limit"):
                raise HTTPException(429,"Please wait before requesting a new OTP.")
        raise HTTPException(401,"Identity verification failed. Check details or request a new code.")
    if r.status_code==204:return {}
    try: return r.json()
    except ValueError: raise HTTPException(503,"Invalid identity provider response.")

def verified(token,phone,aal):
    if not token: raise HTTPException(401,"Missing provider session.")
    profile=call("GET","/user",token=token)
    # Inspect claims only after the *same token* was authenticated by the configured trusted provider.
    try:
        claims=jwt.decode(token,options={"verify_signature":False})
        subject=str(uuid.UUID(profile["id"]))
        if not (claims["sub"]==subject and claims["iss"]==config.SUPABASE_URL+"/auth/v1"): raise ValueError()
        if not (claims["aud"]=="authenticated" and claims["exp"]>time.time() and claims["aal"]==aal): raise ValueError()
        if not (profile.get("phone_confirmed_at") and str(profile.get("phone","")).lstrip("+")==phone.lstrip("+")): raise ValueError()
    except (AssertionError,KeyError,ValueError,TypeError,jwt.PyJWTError):
        raise HTTPException(401,"Provider identity or assurance mismatch.")
    return subject,profile

def audit(db,user,event,actor=None):
    from app.routes.grievances import _log_audit
    _log_audit(db,"ACCESS","Civic identity",event,user.user_code,actor or user.user_code)

def issue(db,user,mfa=False):
    token="civ_"+secrets.token_urlsafe(32)
    db.add(CivicSession(digest=digest(token),user_id=user.id,expires_at=now()+timedelta(minutes=30 if mfa else 60),mfa=mfa))
    audit(db,user,"MFA session issued" if mfa else "Citizen session issued")
    db.commit()
    return {"access_token":token,"token_type":"bearer","user":serialize_user(user)}

def authenticate(db,token):
    row=db.get(CivicSession,digest(token)) if token.startswith("civ_") and len(token)<100 else None
    user=db.get(User,row.user_id) if row and not row.revoked and aware(row.expires_at)>now() else None
    if not user or not user.is_active or not user.provider_subject or user.provider_issuer!=issuer() or user.auth_provider!="supabase" or (user.role!="citizen" and not row.mfa):
        raise HTTPException(401,"Session invalid or revoked.")
    if not phone_allowed(user.phone, citizen=user.role == "citizen"):
        raise HTTPException(401,"Account unavailable in this authentication mode.")
    return user
def cipher():
    # Domain-separated key; encrypted challenges do not expose PII or provider tokens in Valkey.
    return Fernet(base64.urlsafe_b64encode(hmac.new(config.JWT_SECRET_KEY.encode(),b"civic-challenge-v1",hashlib.sha256).digest()))
def save_stage(key,data):
    blob=json.dumps({"key":key,"data":data}).encode()
    store.put(key,cipher().encrypt(blob).decode(),300)
def start(phone,data,create=False):
    require_phone(phone)
    store.limit("sms:"+private_key(phone),5,900)
    store.limit("sms-day:"+private_key(phone),12,86400)
    call("POST","/otp",{"phone":phone,"create_user":create,"channel":"sms"})
    cid=secrets.token_urlsafe(24)
    save_stage("identity:"+cid,{**data,"phone":phone})
    return {"otp_required":True,"challenge_id":cid,"phone_hint":"••••••"+phone[-4:]}

def read_stage(cid,kind):
    key=kind+":"+cid
    store.limit(kind+"-verify:"+private_key(cid),5,300)
    raw=store.get(key)
    if not raw: raise HTTPException(401,"Challenge expired. Start again.")
    try:
        envelope=json.loads(cipher().decrypt(raw.encode(),ttl=300))
        if envelope["key"]!=key:raise ValueError()
        return key,envelope["data"]
    except (InvalidToken,ValueError,KeyError,TypeError):raise HTTPException(401,"Invalid or expired challenge.")

def finish_otp(db,cid,code):
    key,data=read_stage(cid,"identity")
    require_phone(data["phone"])
    response=call("POST","/verify",{"phone":data["phone"],"token":code,"type":"sms"})
    token=response.get("access_token")
    subject,profile=verified(token,data["phone"],"aal1")
    if not store.take(key): raise HTTPException(401,"Challenge already used.")
    if "new" in data:
        from app.routes.auth import _taken,_next_user_code
        n=data["new"]
        if _taken(db,n["username"],n["email"],n["phone"]) or db.scalar(select(User).where(User.provider_subject==subject)):
            raise HTTPException(409,"Account already exists.")
        n["adult_attested_at"]=datetime.fromisoformat(n["adult_attested_at"])
        user=User(user_code=_next_user_code(db,"CIT"),role="citizen",auth_provider="supabase",provider_subject=subject,provider_issuer=issuer(),**n)
        db.add(user);db.flush()
        from app.routes.grievances import _log_audit
        _log_audit(db,user.user_code,"DPDP",json.dumps({"purpose":"registration","version":"1"}),"Accepted",user.user_code)
        audit(db,user,"Adult self-attestation recorded")
        return issue(db,user)
    user=db.scalar(select(User).where(User.id==data["uid"]).with_for_update())
    if not user or user.phone!=data["phone"] or user.access_version!=data.get("access_version"):
        raise HTTPException(401,"Account unavailable.")
    require_phone(user.phone, citizen=user.role=="citizen")
    if user.provider_subject and (user.provider_subject!=subject or user.provider_issuer!=issuer()):
        raise HTTPException(403,"Identity mismatch.")
    if db.scalar(select(User.id).where(User.provider_subject==subject,User.id!=user.id)):
        raise HTTPException(403,"Identity already bound.")
    if user.role=="citizen":
        if not user.is_active or not user.provider_subject and not data.get("password_proof"):
            raise HTTPException(403,"Existing account requires password migration.")
        user.provider_subject=subject;user.provider_issuer=issuer();user.auth_provider="supabase"
        if not user.adult_attested_at:
            if not data.get("adult_attested_at"):raise HTTPException(403,"Adult self-attestation required.")
            user.adult_attested_at=datetime.fromisoformat(data["adult_attested_at"]);audit(db,user,"Adult self-attestation recorded")
        return issue(db,user)
    if not user.is_active and not valid_invite(user,data.get("invite_digest")):
        raise HTTPException(403,"Staff invitation unavailable.")
    if user.is_active and not user.provider_subject:
        raise HTTPException(403,"Staff must be re-invited by an administrator.")
    factors=[f for f in profile.get("factors",[]) if f.get("factor_type")=="totp" and f.get("status")=="verified"]
    secret=None
    if factors: factor=factors[0]["id"]
    elif user.is_active: raise HTTPException(403,"Staff MFA recovery requires administrator approval.")
    else:
        for f in profile.get("factors",[]):
            if f.get("factor_type")=="totp" and f.get("status")=="unverified" and f.get("friendly_name")=="Aapla Nanded":
                call("DELETE",f"/factors/{f['id']}",token=token)
        enrollment=call("POST","/factors",{"factor_type":"totp","friendly_name":"Aapla Nanded"},token)
        factor=enrollment["id"];secret=enrollment["totp"]["secret"]
    challenge=call("POST",f"/factors/{factor}/challenge",{},token)
    mid=secrets.token_urlsafe(24)
    save_stage("mfa:"+mid,{"uid":user.id,"access_version":user.access_version,"phone":user.phone,"subject":subject,"token":token,"factor":factor,
                  "provider_challenge":challenge["id"],"invite_digest":data.get("invite_digest"),"password_hash":data.get("password_hash")})
    return {"mfa_required":True,"challenge_id":mid,"enrollment_secret":secret}

def valid_invite(user,value):
    return bool(value and user.invite_digest and hmac.compare_digest(value,user.invite_digest)
                and user.invite_expires_at and aware(user.invite_expires_at)>now())

def finish_mfa(db,cid,code):
    key,d=read_stage(cid,"mfa")
    require_phone(d["phone"], citizen=False)
    response=call("POST",f"/factors/{d['factor']}/verify",{"challenge_id":d["provider_challenge"],"code":code},d["token"])
    subject,_=verified(response.get("access_token"),d["phone"],"aal2")
    if subject!=d["subject"] or not store.take(key): raise HTTPException(401,"MFA challenge invalid.")
    user=db.scalar(select(User).where(User.id==d["uid"]).with_for_update())
    if not user or user.role not in ("admin","officer","worker") or user.phone!=d["phone"] or user.access_version!=d["access_version"]:
        raise HTTPException(403,"Staff unavailable.")
    if user.provider_subject and (user.provider_subject!=subject or user.provider_issuer!=issuer()): raise HTTPException(403,"Identity mismatch.")
    if not user.is_active:
        if not valid_invite(user,d["invite_digest"]) or not d["password_hash"]: raise HTTPException(403,"Invitation expired or revoked.")
        user.password_hash=d["password_hash"];user.invite_digest=None;user.invite_expires_at=None
        user.access_version+=1;user.is_active=True;user.provider_subject=subject;user.provider_issuer=issuer();user.auth_provider="supabase"
        audit(db,user,"Staff invitation redeemed; MFA verified")
    elif not user.provider_subject: raise HTTPException(403,"Staff identity not bound.")
    return issue(db,user,True)

def invite(user):
    code=secrets.token_urlsafe(24)
    user.invite_digest=digest(code);user.invite_expires_at=now()+timedelta(hours=24)
    user.access_version=(user.access_version or 0)+1;user.is_active=False;user.auth_provider="supabase"
    return code
