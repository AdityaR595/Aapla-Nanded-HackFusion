"""Signed HTTPS action gateway. n8n/district receiver must deduplicate on Idempotency-Key.
Only generic alerts; no complaint text, names, coordinates, case IDs or sensitive events.
"""
import hashlib,hmac,json,time,re
import httpx
from app import config
from urllib.parse import urlparse

def endpoint(channel):
    url=config.E("NOTIFICATION_"+channel.upper()+"_URL")
    secret=config.E("NOTIFICATION_RELAY_SECRET")
    if not url or len(secret)<32:return None
    p=urlparse(url)
    allowed={x.strip().lower() for x in config.E("NOTIFICATION_APPROVED_HOSTS").split(",") if x.strip()}
    if p.scheme!="https" or p.hostname not in allowed or p.username or p.password or p.fragment:return None
    return url

def send(channel,payload,idempotency_key):
    url=endpoint(channel)
    if not url:raise RuntimeError("Delivery channel unavailable")
    raw=json.dumps(payload,sort_keys=True,separators=(",",":")).encode()
    stamp=str(int(time.time()))
    sig=hmac.new(config.E("NOTIFICATION_RELAY_SECRET").encode(),stamp.encode()+b"."+raw,hashlib.sha256).hexdigest()
    r=httpx.post(url,content=raw,headers={"Content-Type":"application/json","X-Aapla-Timestamp":stamp,"X-Aapla-Signature":sig,"Idempotency-Key":idempotency_key},timeout=8,follow_redirects=False)
    # Receiver acknowledges durable acceptance; never claim handset/mailbox delivery.
    r.raise_for_status()
    if r.json().get("accepted") is not True:raise ValueError("Receiver did not acknowledge")
    return True
