#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${BACKUP_AGE_RECIPIENT:?Set the district recovery public age key}"
: "${BACKUP_DIR:?Set a protected off-host backup destination}"
umask 077
mkdir -p "$BACKUP_DIR"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dir=$(mktemp -d "$BACKUP_DIR/.partial-$stamp-XXXX")
trap 'rm -rf -- "$dir"' EXIT
docker compose exec -T db pg_dump -U postgres -d nanded --format=custom | age -r "$BACKUP_AGE_RECIPIENT" -o "$dir/postgres.dump.age"
docker compose exec -T api tar -C /evidence -czf - . | age -r "$BACKUP_AGE_RECIPIENT" -o "$dir/evidence.tar.gz.age"
(cd "$dir" && sha256sum *.age > SHA256SUMS)
mv "$dir" "$BACKUP_DIR/$stamp"
echo "Encrypted backup written. Object storage, if used, requires its own approved backup."
