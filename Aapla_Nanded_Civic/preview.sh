#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ -e backend/.env ] || [ -e frontend/.env ]; then
  echo "Use a fresh extraction without deployment .env files for preview." >&2
  exit 1
fi
export APP_ENV=development LOCAL_PREVIEW=true VITE_LOCAL_PREVIEW=true
export REDIS_URL='' MSG91_AUTH_KEY='' DIGILOCKER_MODE=sandbox ATTACHMENT_STORAGE=local
export EXPORT_DEMO_TRACES=${EXPORT_DEMO_TRACES:-false} PUBLIC_DEMO_TRACES=${PUBLIC_DEMO_TRACES:-false} GRIEVANCE_DATA_DIR='' LLM_PROVIDER=${LLM_PROVIDER:-heuristic} LOCAL_ASR_URL=${LOCAL_ASR_URL:-}
export AUTH_PROVIDER=legacy APPROVED_DATA_DIR='' APPROVED_MODEL_VALIDATED=false EXPORT_PRIVATE_TRACES=false
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
cd backend
if [ ! -x .venv/bin/python ]; then "${PYTHON_BIN:-python3.12}" -m venv .venv; fi
.venv/bin/python -m pip install -q -r requirements.txt -c requirements.lock
export JWT_SECRET_KEY="$(.venv/bin/python -c 'import secrets;print(secrets.token_hex(32))')"
.venv/bin/python -m alembic upgrade head
(cd ../frontend && npm ci --no-audit --no-fund)
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
.venv/bin/python - "$pid" <<'PY'
import os,sys,time,urllib.request
for _ in range(90):
    time.sleep(1)
    os.kill(int(sys.argv[1]),0)
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/ready",timeout=2) as r:
            if r.status == 200: break
    except OSError: pass
else: raise SystemExit("Preview API failed to start")
PY
cd ../frontend
echo 'Open http://127.0.0.1:5173/preview'
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
