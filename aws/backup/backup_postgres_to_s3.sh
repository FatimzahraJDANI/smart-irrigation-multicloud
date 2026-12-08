#!/usr/bin/env bash
set -euo pipefail
: "${PGHOST:?}" "${PGDATABASE:?}" "${PGUSER:?}" "${AWS_BACKUP_BUCKET:?}"
export PGPASSWORD="${PGPASSWORD:?Définir PGPASSWORD}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
FILE="/tmp/${PGDATABASE}-${STAMP}.dump"
pg_dump --format=custom --no-owner --no-acl --file="$FILE"
aws s3 cp "$FILE" "s3://${AWS_BACKUP_BUCKET}/postgres/${PGDATABASE}/${STAMP}.dump" \
  --sse AES256 --only-show-errors
rm -f "$FILE"
echo "Sauvegarde chiffrée envoyée vers s3://${AWS_BACKUP_BUCKET}/postgres/${PGDATABASE}/${STAMP}.dump"
