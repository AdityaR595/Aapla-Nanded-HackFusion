import json
import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app
from app.database import get_session_factory
from app.models import User
from app.services import store,public_resources
from app.services.security import create_access_token
from app.agents.impact import impact_priority

@pytest.fixture
def client_roles():
    store._mem.clear()
    headers=[]
    with get_session_factory().begin() as db:
        for role in ("citizen","citizen","admin","worker"):
            k=uuid4().hex
            u=User(user_code=k,username=k,full_name="Test",role=role)
            db.add(u);db.flush()
            headers.append({"Authorization":"Bearer "+create_access_token(u)})
    with TestClient(app) as client:yield client,headers

def test_privacy_ownership_and_finalization(client_roles):
    c,(owner,other,admin,worker)=client_roles
    p="/api/v1/privacy/requests"
    response=c.post(p,headers=owner,json={"purpose":"consent_withdrawal","note":"Please remove notifications 9876543210"})
    assert response.status_code==201,response.text
    row=response.json()
    assert "9876543210" not in row["note"]
    assert c.get(p,headers=other).json()==[]
    assert c.get(p,headers=owner).json()[0]["id"]==row["id"]
    assert c.post(p,headers=owner,json={"purpose":"consent_withdrawal","note":"Duplicate request"}).status_code==409
    a="/api/v1/ops/privacy-requests"
    assert c.get(a,headers=worker).status_code==403
    assert c.get(a,headers=admin).status_code==200
    url=a+"/"+row["id"]+"/review"
    body={"state":"completed","decision":"Notification preferences reviewed."}
    assert c.post(url,headers=admin,json=body).status_code==200
    assert c.post(url,headers=admin,json=body).status_code==409
    assert c.get(p,headers=owner).json()[0]["state"]=="completed"

def test_impacts_do_not_downgrade():
    assert impact_priority("Low","hazard",1)=="Critical"
    assert impact_priority("Low","disruption",1)=="High"
    assert impact_priority("Medium","unknown",100)=="High"
    assert impact_priority("Critical","minor",1)=="Critical"

def test_public_map_provider_boundary(monkeypatch):
    monkeypatch.setenv("MAP_TILE_TEMPLATE","https://tile.openstreetmap.org/{z}/{x}/{y}.png")
    monkeypatch.setenv("MAP_TILE_APPROVED_HOST","tile.openstreetmap.org")
    assert public_resources.map_template() is None
    monkeypatch.setenv("MAP_TILE_TEMPLATE","https://maps.example.invalid/{z}/{x}/{y}.png")
    monkeypatch.setenv("MAP_TILE_APPROVED_HOST","maps.example.invalid")
    assert public_resources.map_template() is not None
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:public_resources.tile(15,0,0)
    assert exc.value.status_code==404

def test_body_limit_no_credential_echo(client_roles):
    c,_=client_roles
    r=c.post("/api/v1/auth/login",content=b"x"*6000001,headers={"Content-Type":"application/json"})
    assert r.status_code==413
    assert len(r.content)<200

def test_directory_requires_review(monkeypatch,tmp_path):
    p=tmp_path/"directory.json"
    monkeypatch.setenv("APPROVED_DIRECTORY_FILE",str(p))
    p.write_text(json.dumps({"entries":[]}))
    from fastapi import HTTPException
    with pytest.raises(HTTPException):public_resources.directory()
    p.write_text(json.dumps({"approval_reference":"test fixture","verified_on":"2026-12-29","entries":[]}))
    assert public_resources.directory()["available"]
