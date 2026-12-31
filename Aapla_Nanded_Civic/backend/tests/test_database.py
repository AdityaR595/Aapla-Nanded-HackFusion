from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from app.database import get_engine, get_session_factory
from app.main import app
from app.models import Department, Grievance
from app.routes.grievances import _find_grievance


def config():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


def test_migrated_schema_matches_models():
    command.check(config())
    schema = inspect(get_engine())
    assert {"citizen_id", "assigned_worker_id"} <= {
        fk["constrained_columns"][0] for fk in schema.get_foreign_keys("grievances")
    }
    assert {"ix_grievances_citizen_id_id", "ix_grievances_assigned_worker_id_id",
            "ix_grievances_department_id_id", "ix_grievances_status_id"} <= {
        i["name"] for i in schema.get_indexes("grievances")
    }


def test_upgrade_legacy_data(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(config(), "0003")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(text("INSERT INTO departments (id, name) VALUES (1, 'Test department')"))
        c.execute(text("INSERT INTO grievances (id, source_id, title, description, department_id) "
                       "VALUES (1, 'LEGACY', 'Legacy title', 'Legacy text', 1)"))
    command.upgrade(config(), "head")
    with engine.connect() as c:
        row = c.execute(text("SELECT source_id, description, status, is_sensitive, ai_confidence "
                             "FROM grievances WHERE id=1")).one()
        assert tuple(row) == ("LEGACY", "Legacy text", "Submitted", 1, 0)
    command.check(config())
    command.downgrade(config(), "0003")
    command.upgrade(config(), "head")
    with engine.connect() as c:
        assert c.execute(text("SELECT description FROM grievances WHERE id=1")).scalar_one() == "Legacy text"
    engine.dispose()


def test_migration_refuses_orphans(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'orphans.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(config(), "0003")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(text("INSERT INTO departments (id, name) VALUES (1, 'Test department')"))
        c.execute(text("INSERT INTO grievances (id, title, description, department_id, citizen_id) "
                       "VALUES (1, 'Legacy title', 'Legacy text', 1, 999)"))
    with pytest.raises(RuntimeError, match="Legacy orphaned citizen_id"):
        command.upgrade(config(), "head")
    with engine.connect() as c:
        assert c.execute(text("SELECT citizen_id FROM grievances")).scalar_one() == 999
    engine.dispose()


def test_fk_and_readiness():
    with TestClient(app) as c:
        assert c.get("/ready").json() == {"status": "ready", "database": "connected", "security_store": "local"}
    with get_session_factory()() as db:
        dept = db.scalar(select(Department).limit(1))
        db.add(Grievance(title="Invalid reference", description="Test",
                         department_id=dept.id, citizen_id=999999999))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_postgres_serializes_grievance_updates():
    if get_engine().dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL row locks")
    with TestClient(app):
        pass
    with get_session_factory()() as db:
        dept = db.scalar(select(Department).limit(1))
        g = Grievance(title="Lock test", description="Test", department_id=dept.id)
        db.add(g)
        db.commit()
        gid = g.id
    try:
        with get_session_factory()() as first, get_session_factory()() as second:
            locked = _find_grievance(first, str(gid))
            locked.status = "Assigned"
            second.execute(text("SET LOCAL lock_timeout = '200ms'"))
            with pytest.raises(OperationalError) as exc:
                _find_grievance(second, str(gid))
            assert exc.value.orig.sqlstate == "55P03"
            second.rollback()
            first.commit()
            assert _find_grievance(second, str(gid)).status == "Assigned"
            second.rollback()
    finally:
        with get_session_factory().begin() as db:
            db.delete(db.get(Grievance, gid))
