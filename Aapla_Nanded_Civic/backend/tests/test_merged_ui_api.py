"""API contracts used by restored v3 portal (delivery mocked; OTP verification real)."""
from fastapi.testclient import TestClient
from app.main import app
from app.services import otp, store
from tests.test_lifecycle import who
from app.database import get_session_factory
from app.models import Grievance, Department
from sqlalchemy import select

def test_phone_registration_login_and_directory(monkeypatch):
    store._mem.clear()
    codes=[]
    monkeypatch.setattr(otp, "_send", lambda phone,code: codes.append(code))
    with TestClient(app) as c:
        a="/api/v1/auth"
        body={"username":"merge-phone","full_name":"Merge Citizen","phone":"9812376789","ward":"Nanded","language":"mr","consent_version":"1"}
        r=c.post(a+"/phone-register",json=body)
        assert r.status_code==202 and "access_token" not in r.json(), r.text
        def redeem(response):
            d=c.post(a+"/login/verify",json={"challenge_id":response.json()["challenge_id"],"otp":codes[-1]})
            assert d.status_code==200,d.text
            return {"Authorization":"Bearer "+d.json()["access_token"]}
        h=redeem(r)
        assert c.get(a+"/me",headers=h).json()["user"]["role"]=="citizen"
        assert c.get(a+"/directory",headers=h).status_code==403
        assert c.post(a+"/phone-login",json={"phone":body["phone"],"expected_role":"admin"}).status_code==403
        r=c.post(a+"/phone-login",json={"phone":body["phone"],"expected_role":"citizen"})
        assert r.status_code==200
        redeem(r)
        _, admin=who("merge-admin","admin","+919812376781")
        _, officer=who("merge-officer","officer","+919812376782","Public Works Department")
        wid,_=who("merge-worker","worker","+919812376783","Public Works Department")
        assert any(x["id"]==wid for x in c.get(a+"/directory",headers=officer).json()["users"])
        assert c.post(a+f"/staff/{wid}/disable",headers=officer).status_code==403
        assert c.post(a+f"/staff/{wid}/disable",headers=admin).status_code==200
        assert not any(x["id"]==wid for x in c.get(a+"/directory",headers=officer).json()["users"])
        assert c.get("/api/v1/public/config").json()["departments"]

def test_public_map_privacy():
    store._mem.clear()
    with TestClient(app) as c:
        with get_session_factory()() as db:
            dept=db.scalar(select(Department).limit(1))
            for i in range(5):
                db.add(Grievance(source_id=f"MAP-TEST-{i}", title="Private complaint",description="Private description",
                    status="Submitted",department=dept,latitude=19.71,longitude=77.71,is_sensitive=i>=3))
            db.add(Grievance(source_id="MAP-TEST-ISOLATED",title="Private",description="Private",status="Submitted",department=dept,latitude=19.72,longitude=77.72,is_sensitive=False))
            db.commit()
        r=c.get("/api/v1/public/hotspots")
        assert r.status_code==200
        entries=r.json()["items"]
        cell=next(x for x in entries if x["id"]=="area-19.71-77.71")
        assert cell["linkedCount"]==3
        assert not any(x["id"]=="area-19.72-77.72" for x in entries)
        assert "MAP-TEST" not in r.text and "Private complaint" not in r.text
