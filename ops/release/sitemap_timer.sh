#!/bin/bash
# =============================================================================
# CyberAlertX: hourly sitemap rebuild timer (reads the archive and render cache; never
# renders, publishes or notifies).
#
#   sudo bash $OPS_TOOLS/sitemap_timer.sh install     # back up, install units, enable timer, build once
#   sudo bash $OPS_TOOLS/sitemap_timer.sh uninstall   # disable timer, remove the two units
#   sudo bash $OPS_TOOLS/sitemap_timer.sh check       # read-only status
#
# Runs only from $OPS_TOOLS = /usr/local/lib/cyberalertx/stagec-tools (root-owned, install_tools.sh);
# the unit templates come from $OPS_TOOLS/systemd. Installs only
# cyberalertx-sitemap.{service,timer}; touches no other unit, not .env, not data/,
# not the publishing timers. Without it the API still rebuilds the sitemap on request.
# =============================================================================
set -Eeuo pipefail
MODE=${1:-}
HERE=$(cd "$(dirname "$0")" && pwd)
# Unit templates come from the root-owned installed copy ($HERE/systemd, the approved commit's
# server/systemd), never from the user-writable release.
if [ "${ST_TEST:-0}" = 1 ]; then
  SYSTEMCTL=${ST_SYSTEMCTL:?}; UNIT_DIR=${ST_UNIT_DIR:?}; CUR=${ST_CURRENT:?}; BK_ROOT=${ST_BACKUPS:?}; UNITS_SRC=${ST_UNITS:-$CUR/server/systemd}
else
  SYSTEMCTL=systemctl; UNIT_DIR=/etc/systemd/system; CUR=/home/cax/cyberalertx/current; BK_ROOT=/home/cax/backups; UNITS_SRC=$HERE/systemd
fi
UNITS="cyberalertx-sitemap.service cyberalertx-sitemap.timer"
fail() { trap - ERR; echo "SITEMAP TIMER ${MODE^^} FAILED: $*"; exit 1; }
trap 'fail "unexpected error (line $LINENO): $BASH_COMMAND"' ERR
# Root runs this file: refuse unless it and every file beside it belong to root alone and no
# parent directory is writable by anyone else (ops/release/trust_check.py).
[ "${ST_TEST:-0}" = 1 ] || python3 -I "$HERE/trust_check.py" --tree "$HERE" \
  || { echo "REFUSED: $HERE is not a root-owned location; run the installed copy: sudo bash /usr/local/lib/cyberalertx/stagec-tools/$(basename "$0")"; exit 1; }
[ "${ST_TEST:-0}" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

status() {
  echo "  timer:   $($SYSTEMCTL is-enabled cyberalertx-sitemap.timer 2>/dev/null || true)/$($SYSTEMCTL is-active cyberalertx-sitemap.timer 2>/dev/null || true)"
  echo "  next:    $($SYSTEMCTL show -p NextElapseUSecRealtime --value cyberalertx-sitemap.timer 2>/dev/null || true)"
  echo "  last:    $($SYSTEMCTL show -p Result --value cyberalertx-sitemap.service 2>/dev/null || true)"
}

case "$MODE" in
  check) status ;;
  install)
    for u in $UNITS; do [ -f "$UNITS_SRC/$u" ] || fail "templates lack $u ($UNITS_SRC)"; done
    grep -q 'cyberalertx-sitemap.timer' "$CUR/cyberalertx/tools/sitemap.py" \
      || fail "active release predates the sitemap timer (switch to a release that has it first)"
    # Every Exec line of the service must be the sitemap build and nothing else (comments aside).
    execs=$(grep -E '^[[:space:]]*Exec' "$UNITS_SRC/cyberalertx-sitemap.service" || true)
    [ -n "$execs" ] || fail "service template has no ExecStart"
    others=$(grep -vE '^[[:space:]]*ExecStart=[^ ]+/python -m cyberalertx\.tools\.sitemap build$' <<<"$execs" || true)
    [ -z "$others" ] || fail "service template must only rebuild the sitemap: $others"
    BK=$BK_ROOT/sitemap-timer-$(date +%Y%m%d-%H%M%S); umask 077; mkdir -p "$BK"
    for u in $UNITS; do [ -f "$UNIT_DIR/$u" ] && cp -a "$UNIT_DIR/$u" "$BK/"; done
    for u in $UNITS; do install -m 0644 "$UNITS_SRC/$u" "$UNIT_DIR/.$u.st" && mv -f "$UNIT_DIR/.$u.st" "$UNIT_DIR/$u"; done
    $SYSTEMCTL daemon-reload
    $SYSTEMCTL enable --now cyberalertx-sitemap.timer >/dev/null
    $SYSTEMCTL start cyberalertx-sitemap.service || fail "first build failed or was refused: journalctl -u cyberalertx-sitemap -n 30 (the stored sitemap is unchanged; the timer stays installed; uninstall to revert)"
    trap - ERR
    echo "----- SITEMAP TIMER INSTALLED -----"; status
    echo "  backup:  $BK"
    echo "  revert:  sudo bash $0 uninstall" ;;
  uninstall)
    $SYSTEMCTL disable --now cyberalertx-sitemap.timer >/dev/null 2>&1 || true
    for u in $UNITS; do rm -f "$UNIT_DIR/$u"; done
    $SYSTEMCTL daemon-reload
    trap - ERR
    echo "----- SITEMAP TIMER REMOVED (the stored sitemap is untouched; the API still rebuilds on request) -----" ;;
  *) echo "usage: $0 install | uninstall | check"; exit 2 ;;
esac
