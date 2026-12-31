"""Optional separate HTTPS receiver. Persistent idempotency receipts contain no payload or PII.
After a provider timeout/crash, leave delivery uncertain; operator reconciliation is required.
Run behind the district TLS reverse proxy, not as a public unauthenticated endpoint.
"""
import os, time, hmac, hashlib, json, re, smtplib, ssl
from email.message import EmailMessage
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
import httpx

GENERIC="Aapla Nanded: There is an update. Sign in to your portal to view it."
def setting(key):
    v=os.environ.get(key,"").strip()
    if not v:raise RuntimeError(f"Missing {key}")
    return v

def verify(raw, headers, secret):
    if len(raw)>8192 or len(secret)<32:return False
    stamp=headers.get("x-aapla-timestamp","")
    try:
        if abs(time.time()-int(stamp))>300:return False
    except ValueError:return False
    actual=hmac.new(secret.encode(),stamp.encode()+b"."+raw,hashlib.sha256).hexdigest()
    key=headers.get("idempotency-key","")
    return bool(re.fullmatch(r"[a-f0-9]{48,64}",key)) and hmac.compare_digest(actual,headers.get("x-aapla-signature",""))

def validate(channel,p):
    if not isinstance(p,dict):raise ValueError()
    if channel=="webhook":
        if set(p)!={"type","department","event"} or p["type"]!="department_event" or p["event"] not in {"ROUTED","ASSIGNED","WORK_COMPLETED","PREDICTIVE_ALERT","DEADLINE_BREACHED","REOPENED"} or p["department"] not in json.loads(setting("RELAY_APPROVED_DEPARTMENTS_JSON")):raise ValueError()
    elif channel in ("email","whatsapp"):
        recipient=p.get("recipient","")
        if not isinstance(recipient,str):raise ValueError()
        if channel=="email" and not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+",recipient):raise ValueError()
        if channel=="whatsapp" and not re.fullmatch(r"\+?[1-9]\d{7,14}",recipient):raise ValueError()
        if p.get("type")=="email_verification" and channel=="email":
            if set(p)!={"type","recipient","code","expires_seconds"} or not re.fullmatch(r"\d{6}",p["code"]) or p["expires_seconds"]!=300:raise ValueError()
        elif set(p)!={"type","recipient","message"} or p["type"]!="status_notification" or p["message"]!=GENERIC:raise ValueError()
    else:raise ValueError()

def deliver(channel,p,key):
    if channel=="email":
        msg=EmailMessage()
        msg["From"]=setting("RELAY_SMTP_FROM")
        msg["To"]=p["recipient"]
        msg["Subject"]="Aapla Nanded — verification" if p["type"]=="email_verification" else "Aapla Nanded — portal update"
        msg.set_content(f"Your email verification code is {p['code']}. Expires in five minutes." if p["type"]=="email_verification" else GENERIC)
        with smtplib.SMTP_SSL(setting("RELAY_SMTP_HOST"),int(os.getenv("RELAY_SMTP_PORT","465")),timeout=5,context=ssl.create_default_context()) as c:
            c.login(setting("RELAY_SMTP_USER"),setting("RELAY_SMTP_PASSWORD"))
            if c.send_message(msg):raise RuntimeError("SMTP rejected recipient")
    elif channel=="whatsapp":
        body={"integrated_number":setting("RELAY_MSG91_WHATSAPP_NUMBER"),"content_type":"template","payload":{"type":"template","template":{"name":setting("RELAY_MSG91_WHATSAPP_TEMPLATE"),"language":{"code":os.getenv("RELAY_MSG91_WHATSAPP_LANGUAGE","en"),"policy":"deterministic"},"to_and_components":[{"to":[p["recipient"].lstrip("+")],"components":{}}]}}}
        r=httpx.post("https://control.msg91.com/api/v5/whatsapp/whatsapp-outbound-message/bulk",headers={"authkey":setting("RELAY_MSG91_WHATSAPP_AUTHKEY"),"accept":"application/json"},json=body,timeout=5,follow_redirects=False)
        r.raise_for_status()
        result=r.json()
        if not (result.get("success") is True or result.get("type")=="success" or result.get("status")=="success"):raise RuntimeError("Unconfirmed provider acceptance")
    else:
        from urllib.parse import urlparse
        url=setting("RELAY_N8N_WEBHOOK_URL")
        if urlparse(url).scheme!="https":raise RuntimeError("HTTPS required")
        r=httpx.post(url,json=p,headers={"Authorization":"Bearer "+setting("RELAY_N8N_TOKEN"),"Idempotency-Key":key},timeout=5,follow_redirects=False)
        r.raise_for_status()
        if r.json().get("accepted") is not True:raise RuntimeError("Unconfirmed webhook acceptance")

@asynccontextmanager
async def lifespan(app):
    url=setting("RELAY_DATABASE_URL")
    if not url.startswith("postgresql"):raise RuntimeError("Relay requires durable PostgreSQL storage")
    app.state.engine=create_engine(url,pool_pre_ping=True)
    with app.state.engine.begin() as db:
        db.execute(text("CREATE TABLE IF NOT EXISTS relay_receipts (id varchar(64) PRIMARY KEY, channel varchar(16) NOT NULL, fingerprint varchar(64) NOT NULL, state varchar(20) NOT NULL, created_at timestamp DEFAULT CURRENT_TIMESTAMP)"))
    yield
    app.state.engine.dispose()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
@app.post("/relay/{channel}")
async def receive(channel:str,request:Request):
    from starlette.concurrency import run_in_threadpool
    raw=await request.body();secret=setting("NOTIFICATION_RELAY_SECRET")
    if not verify(raw,request.headers,secret):raise HTTPException(403,"Invalid signature")
    try:
        payload=json.loads(raw);validate(channel,payload)
    except (ValueError,KeyError,TypeError):raise HTTPException(422,"Invalid notification")
    key=request.headers["idempotency-key"]
    fingerprint=hmac.new(secret.encode(),channel.encode()+b"."+raw,hashlib.sha256).hexdigest()
    engine=request.app.state.engine
    def process():
        try:
            with engine.begin() as db:
                db.execute(text("INSERT INTO relay_receipts (id,channel,fingerprint,state) VALUES (:id,:channel,:fp,'processing')"),dict(id=key,channel=channel,fp=fingerprint))
        except IntegrityError:
            with engine.connect() as db:
                row=db.execute(text("SELECT channel,fingerprint,state FROM relay_receipts WHERE id=:id"),dict(id=key)).one()
            if row.channel==channel and hmac.compare_digest(row.fingerprint,fingerprint) and row.state=="accepted":return {"accepted":True}
            raise HTTPException(409,"Duplicate with unresolved delivery; reconcile before retry")
        try:
            deliver(channel,payload,key)
        except Exception:
            with engine.begin() as db:db.execute(text("UPDATE relay_receipts SET state='uncertain' WHERE id=:id"),dict(id=key))
            raise HTTPException(503,"Provider acceptance unconfirmed")
        with engine.begin() as db:db.execute(text("UPDATE relay_receipts SET state='accepted' WHERE id=:id"),dict(id=key))
        return {"accepted":True}
    return await run_in_threadpool(process)
