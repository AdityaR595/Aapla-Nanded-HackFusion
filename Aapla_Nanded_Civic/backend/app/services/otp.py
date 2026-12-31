import hashlib,hmac,json,logging,secrets
import httpx
from fastapi import HTTPException
from app.config import DEV,JWT_SECRET_KEY,MSG91_AUTH_KEY,MSG91_TEMPLATE_ID
from app.services import store
def _mac(cid,code): return hmac.new(JWT_SECRET_KEY.encode(),f"{cid}:{code}".encode(),hashlib.sha256).hexdigest()
def _send(phone,code):
    if not MSG91_AUTH_KEY:
        if DEV: logging.warning("DEV OTP for %s: %s",phone,code); return
        raise HTTPException(503,"SMS service is not configured.")
    res=httpx.post("https://control.msg91.com/api/v5/flow/",headers={"authkey":MSG91_AUTH_KEY},timeout=10,
        json={"template_id":MSG91_TEMPLATE_ID,"recipients":[{"mobiles":phone.lstrip("+"),"otp":code}]})
    if res.status_code!=200 or res.json().get("type")!="success": raise HTTPException(502,"Could not send OTP.")
def challenge(phone,data):
    store.limit(f"otp10:{phone}",3,600); store.limit(f"otpday:{phone}",10,86400)
    cid,code=secrets.token_urlsafe(24),f"{secrets.randbelow(10**6):06d}"
    _send(phone,code)
    store.put("otp:"+cid,json.dumps({**data,"mac":_mac(cid,code)}),300)
    return {"otp_required":True,"challenge_id":cid,"phone_hint":"******"+phone[-4:]}
def redeem(cid,code):
    raw=store.get("otp:"+cid)
    if not raw or store.hit("tries:"+cid,300)>5: raise HTTPException(400,"OTP expired. Sign in again.")
    data=json.loads(raw)
    if not hmac.compare_digest(data["mac"],_mac(cid,code)) or not store.take("otp:"+cid):
        raise HTTPException(401,"Invalid OTP.")
    return data
