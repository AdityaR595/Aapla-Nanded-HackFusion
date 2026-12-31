from fastapi.testclient import TestClient
from app.main import app
from app.services import otp

def test_auth_and_access(monkeypatch):
    codes=[]; monkeypatch.setattr(otp,"_send",lambda p,c:codes.append(c))
    with TestClient(app) as c:
        a="/api/v1/auth"
        assert c.get("/api/v1/grievances").status_code==401
        assert c.get("/api/v1/ai/audit-logs").status_code==401
        assert c.post(a+"/firebase",json={}).status_code==404
        r=c.post(a+"/register",json={"consent_version":"1", "username":"asha","full_name":"Asha K","phone":"9812345678","password":"long-password-1"})
        assert r.status_code==202 and "access_token" not in r.json()
        v=c.post(a+"/login/verify",json={"challenge_id":r.json()["challenge_id"],"otp":codes[-1]})
        h={"Authorization":"Bearer "+v.json()["access_token"]}
        assert c.get("/api/v1/grievances",headers=h).json()["count"]==0
        g=c.post("/api/v1/grievances",headers=h,json={"title":"Water leak","consent_version":"1", "original_text":"pipe burst","department":"Water Supply & Drainage"})
        assert g.status_code==201
        r=c.post(a+"/login",json={"identifier":"asha","password":"long-password-1"})
        assert r.json()["otp_required"]
        bad="000000" if codes[-1]!="000000" else "111111"
        assert c.post(a+"/login/verify",json={"challenge_id":r.json()["challenge_id"],"otp":bad}).status_code==401
        assert 429 in [c.post(a+"/login",json={"identifier":"z","password":"nope1234"}).status_code for _ in range(12)]

def test_digilocker_pkce():
    from urllib.parse import urlsplit, parse_qs
    from app.services import store
    store._mem.clear()
    with TestClient(app) as c:
        d="/api/v1/auth/digilocker"
        def code():
            start=c.get(d+"/login").json()
            to=c.get(start["authorize_url"],follow_redirects=False).headers["location"]
            return {k:v[0] for k,v in parse_qs(urlsplit(to).query).items()}
        good=code()
        assert c.post(d+"/callback",json={**good,"state":"tampered"}).status_code==400
        other=code()
        assert c.post(d+"/callback",json={"code":other["code"],"state":good["state"]}).status_code==401
        fresh=code()
        r=c.post(d+"/callback",json=fresh)
        assert r.json()["user"]["role"]=="citizen"
        assert c.post(d+"/callback",json=fresh).status_code==400
