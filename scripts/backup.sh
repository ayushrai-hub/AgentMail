#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${ROOT}/.run/backups"
mkdir -p "${DEST}"

pg_dump --format=custom --file="${DEST}/agentmail_lab-${STAMP}.dump" agentmail_lab
echo "Wrote ${DEST}/agentmail_lab-${STAMP}.dump"
