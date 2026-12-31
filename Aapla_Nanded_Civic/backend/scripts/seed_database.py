"""Validate and import a normalized historical grievances CSV."""
import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

# Permit both `python scripts/seed_database.py` and module invocation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_session_factory
from app.models import Department, Grievance

REQUIRED = {"source_id", "title", "description", "department"}
LIMITS = {"source_id": 200, "title": 300, "department": 200, "status": 100}


def read_csv(path: Path) -> list[dict]:
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError("CSV is empty or has no header")
        reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("CSV has duplicate column names")
        missing = REQUIRED - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
        for line, raw in enumerate(reader, start=2):
            if None in raw:
                raise ValueError(f"Row {line}: more values than columns")
            row = {key: (raw.get(key) or "").strip() for key in REQUIRED | {"status", "created_at"}}
            missing_values = [key for key in sorted(REQUIRED) if not row[key]]
            if missing_values:
                raise ValueError(f"Row {line}: missing {', '.join(missing_values)}")
            row["status"] = "Submitted" if row["status"].lower() in {"", "submitted"} else row["status"]
            for field, limit in LIMITS.items():
                if len(row[field]) > limit:
                    raise ValueError(f"Row {line}: {field} exceeds {limit} characters")
            if row["source_id"] in seen:
                raise ValueError(f"Row {line}: duplicate source_id {row['source_id']!r}")
            seen.add(row["source_id"])
            if row["created_at"]:
                try:
                    created_at = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                    if created_at.tzinfo is None or created_at.utcoffset() is None:
                        raise ValueError("timezone required")
                    row["created_at"] = created_at
                except ValueError as exc:
                    raise ValueError(f"Row {line}: created_at must be ISO 8601 with timezone") from exc
            else:
                row["created_at"] = None
            rows.append(row)
    if not rows:
        raise ValueError("CSV contains no data rows")
    return rows


def import_rows(session, rows: list[dict]) -> tuple[int, int]:
    departments = {department.name: department for department in session.scalars(select(Department))}
    existing = set(session.scalars(select(Grievance.source_id).where(Grievance.source_id.is_not(None))))
    imported = skipped = 0
    for row in rows:
        if row["source_id"] in existing:
            skipped += 1
            continue
        department = departments.get(row["department"])
        if department is None:
            department = Department(name=row["department"])
            session.add(department)
            departments[department.name] = department
        values = {key: row[key] for key in ("source_id", "title", "description", "status")}
        if row["created_at"] is not None:
            values["created_at"] = row["created_at"]
        session.add(Grievance(department=department, **values))
        existing.add(row["source_id"])
        imported += 1
    return imported, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--validate-only", action="store_true", help="validate without connecting to the database")
    args = parser.parse_args()
    try:
        rows = read_csv(args.csv_file)
        if args.validate_only:
            print(f"Validated {len(rows)} rows; no database changes made.")
            return 0
        with get_session_factory().begin() as session:
            imported, skipped = import_rows(session, rows)
        print(f"Imported {imported} grievances; skipped {skipped} existing source IDs.")
        return 0
    except (OSError, UnicodeError, csv.Error, ValueError, RuntimeError, SQLAlchemyError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
