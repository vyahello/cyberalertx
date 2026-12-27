#!/usr/bin/env bash
# Daily backup of the JSON state under data/ and of the Postgres archive.
#
# Run by cron: see /etc/cron.d/cax-backup (created by setup.sh).
# Or manually: sudo -u cax /usr/local/bin/cax-backup
#
# Strategy:
#   - tar.gz of /home/cax/cax/data/ → ~/backups/data-YYYYMMDD.tar.gz
#   - pg_dump of the local database → ~/backups/pg-YYYYMMDD.dump
#   - Rotate: keep last 14 days; older snapshots are deleted.
#   - Off-site (S3 / Backblaze) — out of scope; bolt on if needed.
#
# Postgres is NOT only a mirror: items.json keeps the newest 200 stories, the
# database holds every older one (the article archive). It runs on this host
# since 27 Dec 2026 (ops/postgres/compose.yaml), so this is its only backup.
# Restore: docker exec -i cyberalertx-postgres pg_restore -U cyberalertx \
#            -d cyberalertx --no-owner --clean --if-exists < pg-<date>.dump

set -euo pipefail
# The archive holds editorial state and visitor analytics (IP addresses):
# owner-only, like data/ itself. (Archives made before 5 Nov 2026 were 0664.)
umask 077

APP_USER="${APP_USER:-cax}"
APP_DIR="${APP_DIR:-/home/${APP_USER}/cax}"
BACKUP_DIR="${BACKUP_DIR:-/home/${APP_USER}/backups}"
RETAIN_DAYS=14

mkdir -p "${BACKUP_DIR}"

DATE="$(date +%Y%m%d-%H%M%S)"
ARCHIVE="${BACKUP_DIR}/data-${DATE}.tar.gz"

tar -czf "${ARCHIVE}" -C "${APP_DIR}" data/

# Rotate. Top level only: the subdirectories are per-change backups, some of
# them root-only, and a find that cannot enter them would end the script here.
find "${BACKUP_DIR}" -maxdepth 1 -name 'data-*.tar.gz' -mtime "+${RETAIN_DAYS}" -delete

echo "✓ Backup ${ARCHIVE} ($(du -h "${ARCHIVE}" | cut -f1))"

# Postgres: a failed dump never touches the data/ archive above or an older
# dump, and the job exits non-zero.
PG_CONTAINER="${PG_CONTAINER:-cyberalertx-postgres}"
DUMP="${BACKUP_DIR}/pg-${DATE}.dump"
if docker exec "${PG_CONTAINER}" pg_dump -U cyberalertx -d cyberalertx -Fc > "${DUMP}.part" \
   && docker exec -i "${PG_CONTAINER}" pg_restore -l < "${DUMP}.part" | grep -q 'TABLE DATA public news_items'; then
  mv "${DUMP}.part" "${DUMP}"
  find "${BACKUP_DIR}" -maxdepth 1 -name 'pg-*.dump' -mtime "+${RETAIN_DAYS}" -delete
  echo "✓ Backup ${DUMP} ($(du -h "${DUMP}" | cut -f1))"
else
  rm -f "${DUMP}.part"
  echo "✗ Postgres backup FAILED (${PG_CONTAINER})" >&2
  exit 1
fi
