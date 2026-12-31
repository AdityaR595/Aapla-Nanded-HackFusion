import csv
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from app.database import Base, get_session_factory
from app.main import app
from app.models import CategoryPolicy, CivicDepartment, HistoricalCase, Grievance, User, DatasetManifest
from app.services.civic_data import load_snapshot, import_snapshot, resolve_policy, historical_precedents
from app.services.security import create_access_token
from app.services import store

DIR = Path(__file__).resolve().parents[1] / "datasets"

def test_snapshot_and_separation():
    snapshot = load_snapshot(DIR)
    assert (len(snapshot.departments), len(snapshot.policies), len(snapshot.cases)) == (20,30,800)
    assert len({r["taluka_key"] for r in snapshot.jurisdictions}) == 16
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        assert import_snapshot(db, snapshot) == "imported"
    with Session(engine) as db, db.begin():
        assert import_snapshot(db, snapshot) == "unchanged"
        assert db.scalar(select(func.count()).select_from(Grievance)) == 0
        assert db.scalar(select(func.count()).select_from(HistoricalCase)) == 800
        assert db.get(DatasetManifest, 1).fingerprint == snapshot.fingerprint
    engine.dispose()

def altered(tmp_path, file, change):
    for path in DIR.glob("*.csv"):
        shutil.copy(path, tmp_path / path.name)
    p = tmp_path / file
    with p.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f); fields = reader.fieldnames; rows = list(reader)
    change(rows)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    return tmp_path

@pytest.mark.parametrize("file,change", [
    ("grievance_category_master.csv", lambda rows: rows[0].update(responsible_department_id="MISSING")),
    ("grievance_category_master.csv", lambda rows: rows[0].update(sensitive="True",auto_resolution_allowed="True")),
    ("department_directory.csv", lambda rows: rows[0].update(is_real_contact="True")),
    ("mock_grievance_history.csv", lambda rows: rows[0].update(sla_days="999")),
    ("mock_grievance_history.csv", lambda rows: rows.append(rows[0])),
    ("mock_grievance_history.csv", lambda rows: rows[0].update(broad_location_taluka="OUTSIDE")),
    ("mock_grievance_history.csv", lambda rows: rows[0].update(resolution_date="1900-01-01")),
])
def test_invalid_pack_rejected(tmp_path, file, change):
    with pytest.raises(ValueError):
        load_snapshot(altered(tmp_path, file, change))

def test_different_snapshot_refused(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        import_snapshot(db, load_snapshot(DIR))
    changed = altered(tmp_path, "department_directory.csv", lambda rows: rows[0].update(notes="Different notes"))
    with Session(engine) as db, pytest.raises(ValueError, match="Dataset differs"), db.begin():
        import_snapshot(db, load_snapshot(changed))
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(HistoricalCase)) == 800
    engine.dispose()

def test_data_driven_policy_gate():
    with TestClient(app):
        with get_session_factory()() as db:
            routine = resolve_policy(db, "C001", " nAnDeD ", .95)
            assert routine["routine_candidate"] and routine["policy"]["sla_days"] == 5
            assert not routine["auto_close_authorized"] and routine["requires_citizen_confirmation"]
            sensitive = db.scalars(select(CategoryPolicy).where(CategoryPolicy.sensitive | CategoryPolicy.identity_hiding)).all()
            for cat in sensitive:
                outcome = resolve_policy(db, cat.category_id, "Nanded", 1)
                assert outcome["requires_human_review"] and not outcome["auto_close_authorized"]
            for cid, location, confidence in [("C001","Outside",.99), ("C001",None,.99), ("C001","Nanded",.2),
                                               ("C001","Nanded",None), ("MISSING","Nanded",1), ("C027","Nanded",1)]:
                assert resolve_policy(db,cid,location,confidence)["requires_human_review"]
            assert resolve_policy(db,"C001","Nanded",1, user_marked_sensitive=True)["requires_human_review"]
            assert resolve_policy(db,"C001","Nanded",1, injection_flagged=True)["requires_human_review"]
            assert historical_precedents(db,"child protection","C018") == []
            assert historical_precedents(db,"potholes damaged road","C001")

def token(role, department=None):
    import secrets
    code = "KB-"+secrets.token_hex(5)
    with get_session_factory().begin() as db:
        user = User(user_code=code, username=code, full_name=code, role=role, department_name=department)
        db.add(user); db.flush()
        return {"Authorization": "Bearer " + create_access_token(user)}

def test_api_guards_and_filters():
    store._mem.clear()
    base = "/api/v1/knowledge"
    with TestClient(app) as client:
        admin = token("admin")
        officer = token("officer","Water Supply Department")
        citizen = token("citizen")
        assert client.get(base+"/summary").status_code == 401
        assert client.get(base+"/history",headers=citizen).status_code == 403
        assert client.get(base+"/summary",headers=officer).status_code == 403
        summary = client.get(base+"/summary",headers=admin).json()
        assert summary["historical_cases"] == 800 and summary["protected_cases"] == 127
        assert summary["completed_cases"] == 496 and summary["unresolved_cases"] == 304
        assert client.get(base+"/categories/C999",headers=admin).status_code == 404
        assert len(client.get(base+"/categories",headers=admin).json()["categories"]) == 30
        assert len(client.get(base+"/departments",headers=admin).json()["departments"]) == 20
        assert client.get(base+"/history?category_id=C018",headers=admin).json()["cases"] == []
        cases = client.get(base+"/history?limit=100",headers=officer).json()["cases"]
        assert cases and all(c["department_id"]=="D002" for c in cases)
        assert client.get(base+"/history?department_id=D001",headers=officer).json()["cases"] == []
        assert client.get(base+"/history?limit=101",headers=admin).status_code == 422
        gate = client.post(base+"/policy/evaluate",headers=admin,json={"category_id":"C010","taluka":"Nanded","confidence":1}).json()
        assert gate["requires_human_review"] and not gate["auto_close_authorized"]
