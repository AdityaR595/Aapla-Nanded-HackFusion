import os
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

# The override is only for an empty disposable test database.
_database_dir = tempfile.TemporaryDirectory()
os.environ.update(
    APP_ENV="development", LOCAL_PREVIEW="false", EXPORT_DEMO_TRACES="false",
    AUTH_PROVIDER="legacy", OTP_TEST_MODE="false",
    DIGILOCKER_MODE="sandbox", ATTACHMENT_STORAGE="local",
    JWT_SECRET_KEY="t" * 40,
    REDIS_URL="",
    MSG91_AUTH_KEY="",
    GRIEVANCE_DATA_DIR="datasets",
    DATABASE_URL=os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_database_dir.name}/test.db",
)
from app.routes.civic import documents


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        if inspect(engine).get_table_names():
            raise RuntimeError("Tests require a new, empty disposable database.")
    finally:
        engine.dispose()
    command.upgrade(cfg, "head")
    yield
    from app.database import get_engine
    get_engine().dispose()
    _database_dir.cleanup()
