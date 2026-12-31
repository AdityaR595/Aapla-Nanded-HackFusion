#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 deployment/preflight.py "$@"
docker compose config --quiet
docker compose up -d --build
domain="$(sed -n 's/^PUBLIC_DOMAIN=//p' .env)"
for i in $(seq 1 90); do
  if curl -fsS --max-time 8 "https://$domain/ready" >/dev/null; then
    docker compose ps
    echo "HTTPS readiness passed. Complete live acceptance checklist before inviting citizens."
    exit 0
  fi
  sleep 5
done
docker compose ps
echo "Deployment not ready. Review migration, API and gateway status locally." >&2
exit 1
