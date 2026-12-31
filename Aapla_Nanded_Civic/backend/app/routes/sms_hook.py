"""Signed Supabase Send SMS hook for an Indian DLT-approved MSG91 template."""
import base64,hmac,hashlib,json,time,re
import httpx
from fastapi import APIRouter,Request,HTTPException
from app import config
from app.services import store,identity
router=APIRouter(prefix="/api/v1/auth",tags=["SMS delivery"])

@router.post("/sms-hook")
async def send_sms(request:Request):
    if not identity.enabled() or config.SMS_DELIVERY!="msg91":
        raise HTTPException(404,"SMS hook disabled.")
    raw=await request.body()
    if len(raw)>16384: raise HTTPException(413,"Payload too large.")
    wid=request.headers.get("webhook-id","");ts=request.headers.get("webhook-timestamp","")
    try:
        if not wid or abs(time.time()-int(ts))>300: raise ValueError()
        secret=base64.b64decode(config.SMS_HOOK_SECRET.removeprefix("v1,").removeprefix("whsec_"),validate=True)
        expected=base64.b64encode(hmac.new(secret,f"{wid}.{ts}.".encode()+raw,hashlib.sha256).digest()).decode()
        if not any(hmac.compare_digest(s,"v1,"+expected) for s in request.headers.get("webhook-signature","").split()): raise ValueError()
        d=json.loads(raw);phone=str(d["user"]["phone"]).lstrip("+");code=str(d["sms"]["otp"])
        if not re.fullmatch(r"91[6-9]\d{9}",phone) or not re.fullmatch(r"\d{6}",code): raise ValueError()
    except (ValueError,KeyError,TypeError): raise HTTPException(401,"Invalid SMS hook request.")
    key="sms-hook:"+identity.digest(wid)
    if not store.claim(key,"pending",600):
        if store.get(key)=="sent": return {}
        raise HTTPException(409,"SMS request already processing.")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r=await client.post("https://control.msg91.com/api/v5/flow",headers={"authkey":config.MSG91_AUTH_KEY},
                json={"template_id":config.MSG91_TEMPLATE_ID,"recipients":[{"mobiles":phone,"otp":code}]})
        if not r.is_success or r.json().get("type")!="success": raise ValueError()
    except (httpx.HTTPError,ValueError):
        store.take(key)
        raise HTTPException(503,"SMS delivery unavailable.")
    store.put(key,"sent",600)
    return {}
