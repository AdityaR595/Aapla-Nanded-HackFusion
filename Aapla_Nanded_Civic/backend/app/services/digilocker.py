"""MeriPehchaan OAuth 2.0 authorization code flow with PKCE (S256)."""
import base64,hashlib,hmac,secrets
from urllib.parse import urlencode
import httpx
from fastapi import HTTPException
from app import config as C
from app.services import store
def _s256(v): return base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
def login_url():
    if C.DIGILOCKER_MODE!="sandbox" and not all((C.DIGILOCKER_CLIENT_ID,C.DIGILOCKER_CLIENT_SECRET,C.DIGILOCKER_REDIRECT_URI)):
        raise HTTPException(503,"DigiLocker unavailable")
    state,verifier=secrets.token_urlsafe(24),secrets.token_urlsafe(64)
    store.put("dl:"+state,verifier,300)
    q=urlencode({"response_type":"code","client_id":C.DIGILOCKER_CLIENT_ID or "sandbox","redirect_uri":C.DIGILOCKER_REDIRECT_URI,
                 "state":state,"code_challenge":_s256(verifier),"code_challenge_method":"S256"})
    base="/api/v1/auth/digilocker/sandbox-authorize" if C.DIGILOCKER_MODE=="sandbox" else C.DIGILOCKER_AUTHORIZE_URL
    return {"authorize_url":f"{base}?{q}","state":state}
def sandbox_code(challenge):
    code=secrets.token_urlsafe(24); store.put("dlc:"+code,challenge,300); return code
def exchange(code,state):
    """Returns the verified profile. State and sandbox codes work once."""
    verifier=store.get("dl:"+state)
    if not verifier or not store.take("dl:"+state): raise HTTPException(400,"Sign-in expired. Start again.")
    if C.DIGILOCKER_MODE=="sandbox":
        challenge=store.get("dlc:"+code)
        if not challenge or not store.take("dlc:"+code) or not hmac.compare_digest(challenge,_s256(verifier)):
            raise HTTPException(401,"DigiLocker sign-in failed.")
        return {"digilockerid":"SANDBOX-CITIZEN-1","name":"Sandbox Citizen (Nanded)"}
    try:
        r=httpx.post(C.DIGILOCKER_TOKEN_URL,timeout=15,data={"grant_type":"authorization_code","code":code,
            "client_id":C.DIGILOCKER_CLIENT_ID,"client_secret":C.DIGILOCKER_CLIENT_SECRET,
            "redirect_uri":C.DIGILOCKER_REDIRECT_URI,"code_verifier":verifier})
        r.raise_for_status(); data=r.json(); data["digilockerid"]
        return data
    except (httpx.HTTPError,KeyError,ValueError): raise HTTPException(401,"DigiLocker sign-in failed.")
