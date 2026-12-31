import os
os.environ["GRIEVANCE_DATA_DIR"] = "datasets"
from tests.test_security import TestClient, app, otp   # sets the test environment
from app.database import get_session_factory
from app.models import User
from app.services.security import create_access_token
from app.services import store

def who(name, role, phone, dept=None):
    with get_session_factory()() as db:
        u = User(user_code=name, username=name, full_name=name, phone=phone, role=role, department_name=dept)
        db.add(u); db.commit(); db.refresh(u)
        return u.id, {"Authorization": "Bearer " + create_access_token(u)}

def test_lifecycle():
    store._mem.clear()
    with TestClient(app) as c:
        G = "/api/v1/grievances"
        _, cit = who("cit9", "citizen", "+919800000001")
        text = "The water pipeline is leaking near the market in Kinwat."
        ai = c.post("/api/v1/ai/intake", headers=cit, json={"text": text}).json()
        assert ai["department"] == "Water Supply Department" and ai["similar_cases"]
        body = {"title": "Leak", "consent_version":"1", "original_text": text, "department": ai["department"]}
        g = c.post(G, headers=cit, json=body).json()
        ref = g.get("id")
        _, off = who("off9", "officer", "+919800000002", ai["department"])
        wid, wrk = who("wrk9", "worker", "+919800000003", ai["department"])
        _, other = who("cit8", "citizen", "+919800000004")
        for step, h, data in [("assign", off, {"worker_id": wid, "instructions": "Fix leak"}), ("start", wrk, None),
                              ("complete", wrk, {"remarks": "Fixed"}), ("verify", off, {"approved": True}),
                              ("citizen-confirm", cit, {"resolved": True})]:
            assert c.post(f"{G}/{ref}/{step}", headers=other, json=data).status_code == 403, step
            r = c.post(f"{G}/{ref}/{step}", headers=h, json=data)
            assert r.status_code == 200, (step, r.text)
        dup = c.post("/api/v1/ai/intake", headers=cit, json={"text": text}).json()
        assert dup["nearby_duplicate"] is None   # resolved cases are not duplicates
        s = c.post("/api/v1/ai/intake", headers=cit, json={"text": "Please arrange a confidential child-protection review for a concern reported in Bahadarpura."}).json()
        assert s["is_sensitive"] and s["needs_human_review"]
        m = c.post("/api/v1/ai/intake", headers=cit, json={"text": "आमच्या भागात पाणी येत नाही"}).json()
        assert m["needs_human_review"] and m["language"] == "Marathi"
        for url in ("/api/v1/ai/analytics", "/api/v1/ai/audit-logs"):
            assert c.get(url, headers=who("a" + url[-4:], "admin", "+9198000000" + str(len(url)))[1]).status_code == 200
