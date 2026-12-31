"""Provider transport simulated; real routes, database, policies and sessions exercised."""
import uuid,time,base64,hmac,hashlib,json
from datetime import timedelta
import jwt
import pytest
from sqlalchemy import select
from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.models import User,Department,Grievance,CivicSession
from app.database import get_session_factory
from app.services import identity,store
from app.services.security import create_access_token
from app.routes import auth

A="/api/v1/auth"
class Provider:
    def __init__(self): self.users={};self.tokens={};self.sent=[]
    def token(self,phone,level):
        p=self.users[phone]
        t=jwt.encode({"sub":p["id"],"iss":identity.issuer(),"aud":"authenticated","exp":int(time.time())+600,"aal":level,"jti":str(uuid.uuid4())},"test-key"*4,algorithm="HS256")
        self.tokens[t]=p;return {"access_token":t}
    def call(self,method,path,body=None,token=None):
        from fastapi import HTTPException
        if path=="/otp":
            phone=body["phone"]
            if phone not in self.users and not body["create_user"]:raise HTTPException(401,"Unknown")
            self.users.setdefault(phone,{"id":str(uuid.uuid4()),"phone":phone,"phone_confirmed_at":"2026-01-01","factors":[]})
            self.sent.append(phone);return {}
        if path=="/verify":
            if body["token"]!="123456":raise HTTPException(401,"Incorrect OTP")
            return self.token(body["phone"],"aal1")
        p=self.tokens[token]
        if path=="/user":return p
        if path=="/factors":
            f={"id":str(uuid.uuid4()),"factor_type":"totp","status":"unverified","friendly_name":"Aapla Nanded"}
            p["factors"].append(f);return {**f,"totp":{"secret":"JBSWY3DPEHPK3PXP"}}
        if path.endswith("/challenge"):return {"id":str(uuid.uuid4())}
        if path.endswith("/verify"):
            if body["code"]!="654321":raise HTTPException(401,"Incorrect MFA")
            for f in p["factors"]:f["status"]="verified"
            return self.token(p["phone"],"aal2")
        raise AssertionError(path)

@pytest.fixture
def prod(monkeypatch):
    store._mem.clear()
    monkeypatch.setattr(config,"AUTH_PROVIDER","supabase")
    monkeypatch.setattr(config,"SUPABASE_URL","https://example.supabase.co")
    monkeypatch.setattr(auth,"APPROVED_JURISDICTIONS",["Nanded","Kinwat"])
    p=Provider();monkeypatch.setattr(identity,"call",p.call)
    with TestClient(app) as c: yield c,p
    store._mem.clear()

def head(r):return {"Authorization":"Bearer "+r.json()["access_token"]}
def redeem(c,r,code="123456"):
    assert r.status_code in (200,202),r.text
    return c.post(A+"/login/verify",json={"challenge_id":r.json()["challenge_id"],"otp":code})
def test_citizen_provider_and_replay(prod):
    c,p=prod
    body={"username":"provider-cit","full_name":"Citizen","phone":"9876543011","date_of_birth":"2000-01-01","ward":"Nanded","password":"a-strong-password","consent_version":"1"}
    assert c.post(A+"/register",json={**body,"date_of_birth":"2020-01-01"}).status_code==422
    assert not p.sent
    r=c.post(A+"/register",json={**body,"role":"admin"})
    assert r.status_code==202 and "access_token" not in r.json()
    assert redeem(c,r,"000000").status_code==401
    v=redeem(c,r);assert v.status_code==200,v.text
    assert v.json()["user"]["role"]=="citizen"
    assert redeem(c,r).status_code==401
    h=head(v);assert c.get(A+"/me",headers=h).status_code==200
    assert c.get(A+"/directory",headers=h).status_code==403
    assert c.get(A+"/digilocker/login").status_code==404
    with get_session_factory()() as db:
        u=db.scalar(select(User).where(User.username=="provider-cit"))
        assert u.adult_attested_at and u.provider_issuer==identity.issuer()
        legacy=create_access_token(u)
        assert c.get(A+"/me",headers={"Authorization":"Bearer "+legacy}).status_code==401
    assert c.post(A+"/logout",headers=h).status_code==200
    assert c.get(A+"/me",headers=h).status_code==401
    assert redeem(c,c.post(A+"/phone-login",json={"phone":body["phone"],"expected_role":"citizen"})).status_code==200

def test_staff_invitation_mfa_scope_revocation(prod):
    c,p=prod
    with get_session_factory()() as db:
        admin=User(user_code="PROD-ADM",username="prod-adm",full_name="District admin",phone="+919876543021",role="admin",can_review_sensitive=True,approval_reference="ORDER-1")
        code=identity.invite(admin);db.add(admin);db.commit()
        department=db.scalar(select(Department.name).limit(1))
    def login(name,role,inv=None):
        return c.post(A+"/login",json={"identifier":name,"password":"a-new-staff-password","expected_role":role,"invitation_code":inv})
    def mfa(r,code="654321"):
        return c.post(A+"/mfa/verify",json={"challenge_id":r.json()["challenge_id"],"otp":code})
    assert login("prod-adm","admin","wrong").status_code==401
    first=redeem(c,login("prod-adm","admin",code))
    assert first.status_code==200 and first.json()["mfa_required"] and first.json()["enrollment_secret"]
    assert "access_token" not in first.json()
    assert mfa(first,"111111").status_code==401
    ad=mfa(first);assert ad.status_code==200,ad.text
    assert mfa(first).status_code==401
    ah=head(ad)
    body={"username":"prod-off","full_name":"Officer","email":"off@example.test","phone":"9876543022","role":"officer","department_name":department,"jurisdiction":"Nanded","approval_reference":"ORDER-2"}
    assert c.post(A+"/staff",headers=ah,json={**body,"jurisdiction":"Unknown"}).status_code==422
    inv=c.post(A+"/staff",headers=ah,json=body)
    assert inv.status_code==201,inv.text
    code=inv.json()["invitation_code"];uid=inv.json()["staff"]["id"]
    assert inv.json()["staff"]["isActive"] is False
    assert c.post(A+"/phone-login",json={"phone":body["phone"],"expected_role":"citizen"}).status_code==401
    first=redeem(c,login("prod-off","officer",code));assert first.json()["mfa_required"]
    of=mfa(first);assert of.status_code==200,of.text
    oh=head(of)
    with get_session_factory()() as db:
        dept=db.scalar(select(Department).where(Department.name==department))
        for name,ward,sensitive in [("ID-LOCAL","Nanded",False),("ID-OTHER","Kinwat",False),("ID-SECRET","Nanded",True)]:
            db.add(Grievance(source_id=name,title=name,description="test",department_id=dept.id,ward=ward,is_sensitive=sensitive))
        db.commit()
    refs={i["id"] for i in c.get("/api/v1/grievances",headers=oh).json()["items"]}
    assert "ID-LOCAL" in refs and "ID-OTHER" not in refs and "ID-SECRET" not in refs
    assert c.get("/api/v1/grievances/ID-SECRET/evidence/before",headers=oh).status_code==403
    assert c.post(A+"/staff",headers=oh,json=body).status_code==403
    next_mfa=redeem(c,login("prod-off","officer"))
    assert next_mfa.json()["mfa_required"] and not next_mfa.json()["enrollment_secret"]
    assert c.post(A+f"/staff/{uid}/disable",headers=ah).status_code==200
    assert c.get(A+"/me",headers=oh).status_code==401
    assert mfa(next_mfa).status_code==403
    again=c.post(A+f"/staff/{uid}/reinvite",headers=ah,json={"department_name":department,"jurisdiction":"Kinwat","approval_reference":"ORDER-3","can_review_sensitive":False})
    assert again.status_code==200,again.text
    first=redeem(c,login("prod-off","officer",again.json()["invitation_code"]))
    assert first.json()["mfa_required"] and not first.json()["enrollment_secret"]
    new=mfa(first);assert new.status_code==200,new.text
    refs={i["id"] for i in c.get("/api/v1/grievances",headers=head(new)).json()["items"]}
    assert "ID-OTHER" in refs and "ID-LOCAL" not in refs
    assert c.get(A+"/me",headers=oh).status_code==401

def test_sms_hook_signature_and_dedup(prod,monkeypatch):
    from app.routes import sms_hook
    c,_=prod
    secret=b"test-secret"*4
    monkeypatch.setattr(config,"SMS_DELIVERY","msg91")
    monkeypatch.setattr(config,"SMS_HOOK_SECRET","v1,whsec_"+base64.b64encode(secret).decode())
    called=[]
    class Response:
        is_success=True
        def json(self):return {"type":"success"}
    class Client:
        def __init__(self,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,**kw):called.append(kw);return Response()
    monkeypatch.setattr(sms_hook.httpx,"AsyncClient",Client)
    raw=json.dumps({"user":{"phone":"+919876543043"},"sms":{"otp":"123456"}}).encode()
    stamp=str(int(time.time()));wid="test-hook"
    sig="v1,"+base64.b64encode(hmac.new(secret,f"{wid}.{stamp}.".encode()+raw,hashlib.sha256).digest()).decode()
    h={"webhook-id":wid,"webhook-timestamp":stamp,"webhook-signature":sig}
    assert c.post(A+"/sms-hook",content=raw,headers={**h,"webhook-signature":"bad"}).status_code==401
    assert c.post(A+"/sms-hook",content=raw,headers=h).status_code==200
    assert c.post(A+"/sms-hook",content=raw,headers=h).status_code==200
    assert len(called)==1
    assert called[0]["json"]["recipients"]==[{"mobiles":"919876543043","otp":"123456"}]

def test_reserved_phone_test_mode_only_citizen(prod,monkeypatch):
    c,p=prod
    phone=config.OTP_TEST_PHONE
    body={"username":"reserved-citizen-test","full_name":"Synthetic Citizen","phone":phone,
          "date_of_birth":"2000-01-01","ward":"Nanded","consent_version":"1"}
    # Normal mode (including production) must not accept the fictional phone.
    assert c.post(A+"/phone-register",json=body).status_code==400
    assert not p.sent
    monkeypatch.setattr(config,"OTP_TEST_MODE",True)
    monkeypatch.setattr(config,"SMS_DELIVERY","supabase_native")
    caps=c.get(A+"/capabilities").json()
    assert caps["otp_test_mode"] is True and caps["otp_test_phone"]==phone
    assert c.post(A+"/phone-register",json={**body,"phone":"+919876543100"}).status_code==400
    assert c.post(A+"/phone-register",json={**body,"phone":"+12025550102"}).status_code==400
    assert c.post(A+"/phone-register",json={**body,"date_of_birth":"2020-01-01"}).status_code==422
    assert c.post(A+"/phone-register",json={**body,"ward":"Unknown"}).status_code==422
    assert not p.sent
    challenge=c.post(A+"/phone-register",json={**body,"role":"admin"})
    assert challenge.status_code==202,challenge.text
    assert p.sent==[phone]
    assert "access_token" not in challenge.json()
    assert redeem(c,challenge,"000000").status_code==401
    result=redeem(c,challenge)
    assert result.status_code==200,result.text
    assert result.json()["user"]["role"]=="citizen"
    assert redeem(c,challenge).status_code==401
    h=head(result)
    assert c.get(A+"/me",headers=h).status_code==200
    assert c.get(A+"/directory",headers=h).status_code==403
    assert c.post(A+"/phone-login",json={"phone":phone,"expected_role":"admin"}).status_code==403
    assert c.post(A+"/phone-register",json=body).status_code==409
    assert c.post(A+"/logout",headers=h).status_code==200
    assert c.get(A+"/me",headers=h).status_code==401
    signed_in=redeem(c,c.post(A+"/phone-login",json={"phone":phone,"expected_role":"citizen"}))
    assert signed_in.status_code==200,signed_in.text
    # Switching off test mode invalidates its existing session and blocks all login routes.
    monkeypatch.setattr(config,"OTP_TEST_MODE",False)
    assert c.get(A+"/me",headers=head(signed_in)).status_code==401
    assert c.get(A+"/capabilities").json()["otp_test_phone"] is None
    assert c.post(A+"/phone-login",json={"phone":phone,"expected_role":"citizen"}).status_code==400
    assert len(p.sent)==2

def test_test_mode_staff_password_login_cannot_request_otp(prod,monkeypatch):
    c,p=prod
    from app.services.security import hash_secret
    monkeypatch.setattr(config,"OTP_TEST_MODE",True)
    monkeypatch.setattr(config,"SMS_DELIVERY","supabase_native")
    with get_session_factory().begin() as db:
        db.add(User(user_code="BLOCKED-STAFF-TEST",username="blocked-staff-test",full_name="Staff Fixture",
                    phone="+919876543105",role="officer",password_hash=hash_secret("a-valid-staff-password")))
    assert c.post(A+"/login",json={"identifier":"blocked-staff-test","password":"a-valid-staff-password","expected_role":"officer"}).status_code==403
    assert not p.sent

def test_production_config_rejects_otp_test_mode():
    import subprocess,os,sys
    env={**os.environ,"APP_ENV":"production","OTP_TEST_MODE":"true","LOCAL_PREVIEW":"false",
         "AUTH_PROVIDER":"supabase","SUPABASE_URL":"https://example.supabase.co",
         "SUPABASE_PUBLISHABLE_KEY":"sb_publishable_test","SMS_DELIVERY":"supabase_native",
         "DIGILOCKER_MODE":"production","GRIEVANCE_DATA_DIR":"","CORS_ORIGINS":"https://example.invalid",
         "REDIS_URL":"redis://localhost:6379/0","ATTACHMENT_STORAGE":"volume",
         "ATTACHMENT_LOCAL_DIR":"/evidence","ATTACHMENT_VOLUME_ENCRYPTION_CONFIRMED":"true"}
    result=subprocess.run([sys.executable,"-c","import app.config"],env=env,capture_output=True,text=True)
    assert result.returncode!=0 and "OTP test mode requires isolated localhost" in result.stderr,result.stderr
