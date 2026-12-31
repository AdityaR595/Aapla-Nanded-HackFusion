"""Prepare localhost-only OTP testing without exposing credentials or overwriting existing files."""
import argparse
import os
import secrets
from pathlib import Path
from configure import ROOT, read, write

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--from", dest="source", type=Path,
                   help="Previous project folder: reuse configured passwords/keys and staging volumes")
    args = p.parse_args()
    paths = [ROOT / ".env", ROOT / "backend/.env"]
    if any(x.exists() for x in paths):
        p.error("Existing configuration found. No files changed; reuse them or choose a fresh extraction.")
    root = read(ROOT / ".env.example")
    back = read(ROOT / "backend/.env.example")
    connected = read(ROOT / "deployment/supabase-connected-project.env.example")
    if args.source:
        old = args.source.expanduser().resolve()
        if not all((old / name).is_file() for name in (".env", "backend/.env")):
            p.error("Previous folder must contain .env and backend/.env")
        root.update(read(old / ".env"))
        back.update(read(old / "backend/.env"))
        for key in ("POSTGRES_PASSWORD", "POSTGRES_APP_PASSWORD", "REDIS_PASSWORD"):
            if not root.get(key):
                p.error(f"Previous .env is missing {key}; do not regenerate an existing DB password")
        if len(back.get("JWT_SECRET_KEY","")) < 32:
            p.error("Previous backend .env is missing a valid JWT_SECRET_KEY")
    else:
        root.update(PUBLIC_DOMAIN="localhost.invalid", ACME_EMAIL="staging@example.invalid")
        for key in ("POSTGRES_PASSWORD", "POSTGRES_APP_PASSWORD", "REDIS_PASSWORD"):
            root[key] = secrets.token_hex(32)
        back["JWT_SECRET_KEY"] = secrets.token_hex(48)
    # Match the existing project credentials. Validated install-generated hex
    # values are URL-safe and Compose-safe. Do not silently rewrite custom keys.
    import re
    for key in ("POSTGRES_PASSWORD","POSTGRES_APP_PASSWORD","REDIS_PASSWORD"):
        if not re.fullmatch(r"[0-9a-fA-F]{64}",root[key]):
            p.error(f"{key} is not an installation-generated 64-character hex value; preserve original configuration manually")
    root.update(PUBLIC_DOMAIN=root.get("PUBLIC_DOMAIN") or "localhost.invalid",
                ACME_EMAIL=root.get("ACME_EMAIL") or "staging@example.invalid",
                APPROVED_DATA_HOST_DIR="./deployment/approved-data")
    back.update(DATABASE_URL=f"postgresql+psycopg://nanded_app:{root['POSTGRES_APP_PASSWORD']}@db:5432/nanded",
                REDIS_URL=f"redis://:{root['REDIS_PASSWORD']}@redis:6379/0",
                CELERY_BROKER_URL=f"redis://:{root['REDIS_PASSWORD']}@redis:6379/1",
                SUPABASE_URL=connected["SUPABASE_URL"],
                SUPABASE_PUBLISHABLE_KEY=connected["SUPABASE_PUBLISHABLE_KEY"],
                SMS_DELIVERY="supabase_native",
                # Base production compose still overrides these at runtime;
                # staging-only values are set exclusively in the staging overlay.
                AUTH_PROVIDER="supabase", OTP_TEST_MODE="false")
    # Do not export a staging-generated configuration as a production approval.
    for key in ("AUTH_PROVIDER_REGION_APPROVAL_REFERENCE","SMS_PROVIDER_APPROVAL_REFERENCE",
                "APPROVED_DATA_REFERENCE","APPROVED_MODEL_EVALUATION_REFERENCE"):
        back[key] = ""
    write(paths[0],root)
    try: write(paths[1],back)
    except Exception:
        paths[0].unlink()
        raise
    print("Local configuration prepared. No key values printed.")
    print("Use the existing aapla-staging project if --from was supplied; otherwise use aapla-otp after stopping older staging containers.")
if __name__ == "__main__":
    main()
