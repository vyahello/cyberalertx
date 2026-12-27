#!/bin/bash
# =============================================================================
# CyberAlertX: point the app at the PostgreSQL on this host (O110), or back.
#
#   bash ops/postgres/use_local_db.sh apply     # .env -> local database, then sync it from JSON
#   bash ops/postgres/use_local_db.sh sync      # only copy newer JSON rows into the local database
#   bash ops/postgres/use_local_db.sh revert    # .env -> the previous database URL
#
# Runs as the app user, no sudo. It changes one line of .env (a 0600 copy is
# kept first) and prints no secret. The long-running services read .env at
# start: afterwards run  sudo systemctl restart cyberalertx-api cyberalertx-run
# =============================================================================
set -Eeuo pipefail
umask 077
MODE=${1:-}
HERE=$(cd "$(dirname "$0")" && pwd)
APP_HOME=${APP_HOME:-$(cd "$HERE/../.." && pwd)}
APP_ROOT=${APP_ROOT:-$HOME/cyberalertx}
BACKUPS=${BACKUPS:-$HOME/backups}/database-url
ENVF=$APP_HOME/.env
KEY=CYBERALERTX_PG_URL
fail() { echo "FAILED ($MODE): $*" >&2; exit 1; }

[ -f "$ENVF" ] || fail "no $ENVF"
[ "$(grep -c "^$KEY=" "$ENVF")" = 1 ] || fail "$ENVF must have exactly one $KEY line"

local_url() {
  local pw; pw=$(sed -n 's/^POSTGRES_PASSWORD=//p' "$APP_ROOT/postgres.env")
  [ -n "$pw" ] || fail "no password in $APP_ROOT/postgres.env"
  echo "postgresql://cyberalertx:$pw@127.0.0.1:5442/cyberalertx?sslmode=disable"
}
# Replace the one line atomically, keeping mode and everything else.
set_url() {
  local tmp; tmp=$(mktemp "$ENVF.XXXXXX")
  NEW_URL=$1 awk -v k="$KEY=" 'index($0, k) == 1 { print k ENVIRON["NEW_URL"]; next } { print }' "$ENVF" > "$tmp"
  [ "$(wc -l < "$tmp")" = "$(wc -l < "$ENVF")" ] || { rm -f "$tmp"; fail "line count changed; .env untouched"; }
  chmod --reference="$ENVF" "$tmp"; mv -f "$tmp" "$ENVF"
}
sync_from_json() {   # JSON is authoritative; idempotent, never deletes
  # shellcheck source=/dev/null
  ( cd "$APP_ROOT/current" && . ops/release/loadenv.sh && loadenv "$ENVF" && export CYBERALERTX_PG_URL="$1" \
    && venv/bin/python -m cyberalertx.tools.import_to_postgres 2>&1 | grep -E '^(Read|Done)' \
    && venv/bin/python -m cyberalertx.tools.import_ai_cache_to_postgres 2>&1 | tail -1 ) || fail "sync from JSON failed"
}
RESTART="now run:  sudo systemctl restart cyberalertx-api cyberalertx-run"

case "$MODE" in
apply|sync)
  n=$(docker exec cyberalertx-postgres psql -U cyberalertx -d cyberalertx -Atc 'select count(*) from news_items') \
    || fail "the local database does not answer"
  [ "$n" -ge "${MIN_ROWS:-3000}" ] || fail "the local database holds only $n stories; restore a dump first"
  url=$(local_url)
  sync_from_json "$url"
  [ "$MODE" = apply ] || exit 0
  if grep -qF "$KEY=$url" "$ENVF"; then echo ".env already uses the local database"; exit 0; fi
  mkdir -p "$BACKUPS"; cp -p "$ENVF" "$BACKUPS/env-$(date +%Y%m%d-%H%M%S)"
  set_url "$url"
  echo "OK: .env uses the local database ($n stories); $RESTART" ;;
revert)
  last=$(find "$BACKUPS" -maxdepth 1 -name 'env-*' 2>/dev/null | sort | tail -1)
  [ -n "$last" ] || fail "no saved .env in $BACKUPS"
  set_url "$(sed -n "s/^$KEY=//p" "$last")"
  echo "OK: .env uses the previous database again; $RESTART" ;;
*) echo "usage: $0 apply|sync|revert"; exit 2 ;;
esac
