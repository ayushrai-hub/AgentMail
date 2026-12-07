#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: scripts/restore.sh <dump-file> [database-name]"
  exit 1
fi

DUMP="$1"
DB_NAME="${2:-agentmail_lab_restore}"

dropdb --if-exists "${DB_NAME}"
createdb "${DB_NAME}"
pg_restore --no-owner --dbname="${DB_NAME}" "${DUMP}"
echo "Restored ${DUMP} into ${DB_NAME}"
