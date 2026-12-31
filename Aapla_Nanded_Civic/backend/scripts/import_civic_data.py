"""Import the three official *synthetic* demo files; never writes live complaints."""
import argparse
from pathlib import Path
from app.config import BASE_DIR, DEV, PREVIEW
from app.database import get_session_factory
from app.services.civic_data import load_snapshot, import_snapshot

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=BASE_DIR / "datasets")
    args = parser.parse_args()
    if not DEV:
        parser.error("APP_ENV=development is required")
    snapshot = load_snapshot(args.directory)
    with get_session_factory().begin() as db:
        result = import_snapshot(db, snapshot)
    print(f"{result}: {len(snapshot.policies)} categories, {len(snapshot.departments)} departments, "
          f"{len(snapshot.cases)} historical cases, {len({r['taluka_key'] for r in snapshot.jurisdictions})} talukas")
    print("Synthetic snapshot SHA-256:", snapshot.fingerprint)

if __name__ == "__main__":
    main()
