#!/usr/bin/env bash
# OptStr database restore from a backup file.
# Usage: ./scripts/restore.sh <backup_file.sql.gz>
#
# WARNING: This drops and recreates the database. Make a fresh backup first.

set -euo pipefail

if [ -z "${1:-}" ]; then
    echo "Usage: $0 <backup_file.sql.gz>"
    exit 1
fi

BACKUP_FILE="$1"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

POSTGRES_USER="${POSTGRES_USER:-optstr}"
POSTGRES_DB="${POSTGRES_DB:-optstr}"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "Error: file not found — $BACKUP_FILE"
    exit 1
fi

echo "[$(date -Is)] Restoring from ${BACKUP_FILE} into database '${POSTGRES_DB}'..."
echo "WARNING: This will DROP and recreate the '${POSTGRES_DB}' database."
read -r -p "Type 'yes' to continue: " confirm
if [ "$confirm" != "yes" ]; then
    echo "Aborted."
    exit 1
fi

# Drop and recreate
docker compose -f "${REPO_DIR}/docker-compose.prod.yml" exec -T db \
    psql -U "$POSTGRES_USER" postgres \
    -c "DROP DATABASE IF EXISTS ${POSTGRES_DB};" \
    -c "CREATE DATABASE ${POSTGRES_DB};"

# Restore
zcat "$BACKUP_FILE" | docker compose -f "${REPO_DIR}/docker-compose.prod.yml" exec -T db \
    psql -U "$POSTGRES_USER" "$POSTGRES_DB"

echo "[$(date -Is)] Restore complete."
