from tests.test_lifecycle import who, TestClient, app
from app.services import store


def test_privacy_and_audit_scoping():
    store._mem.clear()
    with TestClient(app) as c:
        base = "/api/v1"
        _, citizen = who("privacy1", "citizen", "+919999990001")
        _, other = who("privacy2", "citizen", "+919999990002")
        _, officer = who("local1", "officer", "+919999990003", "Sanitation Department")
        _, outside = who("local2", "officer", "+919999990004", "Sanitation & Solid Waste")
        assert c.get(base+"/privacy/export").status_code == 401
        assert c.post(base+"/privacy/consent", headers=citizen, json={
            "purpose":"filing","language":"mr","version":"1"}).json()["accepted"]
        assert c.get(base+"/auth/digilocker/documents", headers=citizen).status_code == 403
        payload = {"title":"Private request", "consent_version":"1", "original_text":"कचरा", "is_sensitive":True}
        assert c.post(base+"/grievances", headers=citizen, json={**payload, "document_id":"invalid"}).status_code == 403
        g = c.post(base+"/grievances", headers=citizen, json=payload).json()
        assert g["department"]=="Sanitation Department" and g["needsHumanReview"]
        assert c.get(base+"/grievances/track/"+g["id"]).status_code == 404
        assert g["id"] not in c.get(base+"/public/summary").text
        own = c.get(base+"/privacy/export", headers=citizen).json()
        assert len(own["consents"]) == 2 and own["grievances"][0]["id"] == g["id"]
        assert not c.get(base+"/privacy/export", headers=other).json()["grievances"]
        logs = c.get(base+"/ai/audit-logs", headers=officer).json()["logs"]
        assert any(x["grievanceId"] == g["id"] and x["integrity"] for x in logs)
        assert g["id"] not in c.get(base+"/ai/audit-logs", headers=outside).text
