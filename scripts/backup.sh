#!/usr/bin/env bash
# OptStr database backup — dumps PostgreSQL and rotates old files.
# Usage: ./scripts/backup.sh [backup_dir] [retain_days]
#
# Runs pg_dump inside the running `db` container and gzips the output.
# Schedule via cron:
#   0 3 * * * /opt/optstr/scripts/backup.sh >> /var/log/optstr-backup.log 2>&1

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"

BACKUP_DIR="${1:-${REPO_DIR}/backups}"
RETAIN_DAYS="${2:-7}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="${BACKUP_DIR}/optstr_${TIMESTAMP}.sql.gz"

POSTGRES_USER="${POSTGRES_USER:-optstr}"
POSTGRES_DB="${POSTGRES_DB:-optstr}"

mkdir -p "$BACKUP_DIR"

echo "[$(date -Is)] Starting backup → ${BACKUP_FILE}"

docker compose -f "${REPO_DIR}/docker-compose.prod.yml" exec -T db \
    pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$BACKUP_FILE"

SIZE="$(du -sh "$BACKUP_FILE" | cut -f1)"
echo "[$(date -Is)] Backup complete — ${SIZE}"

# Rotate: delete dumps older than RETAIN_DAYS
DELETED="$(find "$BACKUP_DIR" -name "optstr_*.sql.gz" -mtime "+${RETAIN_DAYS}" -print -delete | wc -l)"
if [ "$DELETED" -gt 0 ]; then
    echo "[$(date -Is)] Rotated ${DELETED} old backup(s)"
fi
