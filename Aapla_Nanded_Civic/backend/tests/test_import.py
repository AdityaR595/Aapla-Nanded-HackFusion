from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Department, Grievance
from scripts.seed_database import import_rows, read_csv


def test_import_is_repeatable_and_preserves_timestamp(tmp_path):
    csv_file = tmp_path / "grievances.csv"
    csv_file.write_text(
        "source_id,title,description,department,status,created_at\n"
        "A-1, Broken road ,Needs repair, Roads ,open,2024-01-02T10:30:00+05:30\n"
        "A-2,Water,No supply,Roads,,\n", encoding="utf-8")
    rows = read_csv(csv_file)
    assert rows[0]["created_at"] == datetime.fromisoformat("2024-01-02T10:30:00+05:30")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        assert import_rows(session, rows) == (2, 0)
    with Session(engine) as session, session.begin():
        assert import_rows(session, rows) == (0, 2)
        assert session.scalar(select(func.count()).select_from(Department)) == 1
        assert session.scalar(select(func.count()).select_from(Grievance)) == 2
        assert session.scalar(select(Grievance).where(Grievance.source_id == "A-1")).title == "Broken road"


@pytest.mark.parametrize("contents, message", [
    ("source_id,title,description\na,b,c\n", "Missing required columns"),
    ("source_id,title,description,department\na,b,c,d\na,e,f,g\n", "duplicate source_id"),
    ("source_id,title,description,department,created_at\na,b,c,d,2024-01-01\n", "timezone"),
    ("source_id,title,description,department\na,,c,d\n", "missing title"),
])
def test_invalid_csv_is_rejected(tmp_path, contents, message):
    csv_file = tmp_path / "invalid.csv"
    csv_file.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_csv(csv_file)
