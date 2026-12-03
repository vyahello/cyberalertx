#!/bin/bash
# =============================================================================
# CyberAlertX: install the privileged release tools into a root-owned location.
#
#   sudo bash install_tools.sh install <40-char commit>   # fetch, verify, install, switch
#   sudo bash install_tools.sh rollback <version>         # point back to an installed version
#        bash install_tools.sh verify                     # read-only check of the active install
#        bash install_tools.sh status                     # versions and the active one
#
# Layout (all root:root, directories 0755, nothing writable by anyone else):
#   /usr/local/lib/cyberalertx/tools/<commit-12>/   one immutable copy per approved commit
#       release_switch.sh switch_when_idle.sh finalize_release.py verify_release.py
#       settings_check.py loadenv.sh trust_check.py install_tools.sh api_json_reads.sh
#       telegram_activate.sh threads_tokens_timer.sh o35_units.sh sitemap_timer.sh   (0755)
#       api-json-backend.env  the API's JSON-only override, loaded by api_json_reads.sh (0644)
#       systemd/        unit templates of that commit (server/systemd, 0644)
#       MANIFEST        commit, source, install time, sha256 of every file (0644)
#   /usr/local/lib/cyberalertx/stagec-tools -> tools/<commit-12>   the active version ($OPS_TOOLS)
#
# install: the files come from the canonical repository, fetched by root into a
# private temporary directory (never from a user-writable checkout); the commit
# must be on the source's main branch. The new version is built beside the
# active one, verified (ownership, modes, no symlinks, parents, manifest, syntax),
# and only then made active with one atomic rename of the `stagec-tools` link.
# Any failure before that leaves the active tools exactly as they were. Installing
# the version that is already active changes nothing. The newest 3 versions plus
# the active and the previous one are kept; `rollback <version>` re-verifies one
# and makes it active the same way.
#
# Bootstrap (no installed copy yet): fetch this file the same way, as root:
#   docs/operations/OPERATIONS.md, "Privileged release tools".
# Source of truth: this file in the repository; it installs itself.
# =============================================================================
set -Eeuo pipefail
MODE=${1:-}; ARG=${2:-}
HERE=$(cd "$(dirname "$0")" && pwd)
TOOLS="release_switch.sh switch_when_idle.sh finalize_release.py verify_release.py settings_check.py loadenv.sh
trust_check.py install_tools.sh api_json_reads.sh telegram_activate.sh threads_tokens_timer.sh o35_units.sh
sitemap_timer.sh"
DATA_FILES="api-json-backend.env"
if [ "${IT_TEST:-0}" = 1 ]; then
  BASE=${IT_BASE:?}; OWNER=${IT_UID:?}; TOP=${IT_TOP:?}; SOURCE=${IT_SOURCE:?}; CHOWN=:
else
  BASE=/usr/local/lib/cyberalertx; OWNER=0; TOP=/; SOURCE=https://github.com/vyahello/cyberalertx.git; CHOWN=chown
fi
ACTIVE=$BASE/stagec-tools; VERSIONS=$BASE/tools; KEEP=3
fail() { trap - ERR; echo "TOOLS ${MODE^^} FAILED: $*"; echo "  active tools: $(readlink "$ACTIVE" 2>/dev/null || echo none) (unchanged)"; exit 1; }
trap 'fail "unexpected error (line $LINENO): $BASH_COMMAND"' ERR
need_root() { [ "${IT_TEST:-0}" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }; }

# The tools of a version are the ones its own installer lists (its copy of TOOLS above). So an
# older installer installing a commit that adds a tool installs it too, and verify/rollback check
# each version against its own list. Before Phase 1.2 the running installer's list was used:
# installing 47a6e9a with 07e08eb's installer left out the new sitemap_timer.sh (O93).
# Names only (letters, digits, _ . -, ending .sh or .py); the list must name install_tools.sh.
tools_of() {
  local list f
  list=$(awk '/^TOOLS="/ { on = 1; sub(/^TOOLS="/, "") }
              on { if (sub(/".*$/, "")) { print; exit } print }' "$1" 2>/dev/null | tr -s ' \t\n' ' ') || return 1
  [ -n "${list// /}" ] || return 1
  for f in $list; do [[ "$f" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*\.(sh|py)$ ]] || return 1; done
  case " $list " in *" install_tools.sh "*) ;; *) return 1;; esac
  echo $list
}

# Checks one installed version directory; prints problems, returns non-zero on any.
verify_version() {
  local v=$1 tc=$1/trust_check.py bad=0 f want got tools
  [ -f "$tc" ] || { echo "  $v has no trust_check.py"; return 1; }
  python3 -I "$tc" --uid "$OWNER" --top "$TOP" --tree "$v" || bad=1
  [ -f "$v/MANIFEST" ] || { echo "  $v has no MANIFEST"; return 1; }
  while read -r want f; do
    got=$(sha256sum < "$v/$f" 2>/dev/null | cut -d' ' -f1) || got=missing
    [ "$got" = "$want" ] || { echo "  $f differs from MANIFEST"; bad=1; }
  done < <(sed -n 's/^sha256 //p' "$v/MANIFEST")
  # every file present is in the manifest: nothing was added
  while IFS= read -r f; do
    grep -qxF "sha256 $(sha256sum < "$v/$f" | cut -d' ' -f1) $f" "$v/MANIFEST" || { echo "  $f is not in MANIFEST"; bad=1; }
  done < <(cd "$v" && find . -type f ! -name MANIFEST -printf '%P\n' | sort)
  for f in $DATA_FILES; do [ -f "$v/$f" ] || { echo "  $f missing"; bad=1; }; done
  tools=$(tools_of "$v/install_tools.sh") || { echo "  $v: no readable tool list in its install_tools.sh"; return 1; }
  for f in $tools; do
    [ -f "$v/$f" ] || { echo "  $f missing"; bad=1; continue; }
    [ -x "$v/$f" ] || { echo "  $f not executable"; bad=1; }
    case "$f" in
      *.sh) bash -n "$v/$f" 2>/dev/null || { echo "  $f: shell syntax error"; bad=1; };;
      *.py) python3 -I -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$v/$f" 2>/dev/null \
              || { echo "  $f: python syntax error"; bad=1; };;
    esac
  done
  return $bad
}

switch_to() {   # atomically make tools/<id> the active version
  local id=$1 tmp=$BASE/.stagec-tools.switch
  rm -f "$tmp"; ln -s "tools/$id" "$tmp"; $CHOWN -h "$OWNER:$OWNER" "$tmp"
  mv -T "$tmp" "$ACTIVE"
  [ "$(readlink "$ACTIVE")" = "tools/$id" ] || fail "active link is not tools/$id after the switch"
}

prune() {
  local keep_a keep_p n=0 id
  keep_a=$(basename "$(readlink "$ACTIVE")"); keep_p=${1:-}
  while IFS= read -r id; do
    n=$((n + 1))
    [ "$n" -le "$KEEP" ] || [ "$id" = "$keep_a" ] || [ "$id" = "$keep_p" ] || rm -rf -- "${VERSIONS:?}/$id"
  done < <(find "$VERSIONS" -mindepth 1 -maxdepth 1 -type d -regextype egrep -regex '.*/[0-9a-f]{12}' -printf '%T@ %f\n' | sort -rn | cut -d' ' -f2)
}

case "$MODE" in
  status)
    echo "active: $(readlink "$ACTIVE" 2>/dev/null || echo none)"
    for v in "$VERSIONS"/*/; do [ -f "$v/MANIFEST" ] && echo "  $(basename "$v")  $(sed -n 's/^commit=//p; s/^installed_utc=/installed /p' "$v/MANIFEST" | tr '\n' ' ')"; done 2>/dev/null
    exit 0;;
  verify)
    [ -L "$ACTIVE" ] || fail "$ACTIVE is not installed"
    python3 -I "$ACTIVE/trust_check.py" --uid "$OWNER" --top "$TOP" "$ACTIVE" "$BASE" || fail "untrusted path to the tools"
    verify_version "$(cd "$ACTIVE" && pwd -P)" || fail "active version does not verify"
    trap - ERR; echo "TOOLS VERIFIED: $ACTIVE -> $(readlink "$ACTIVE") ($(sed -n 's/^commit=//p' "$ACTIVE/MANIFEST"))"; exit 0;;
  rollback)
    need_root
    [[ "$ARG" =~ ^[0-9a-f]{12}$ ]] && [ -d "$VERSIONS/$ARG" ] || fail "usage: $0 rollback <installed version> (see: $0 status)"
    verify_version "$VERSIONS/$ARG" || fail "version $ARG does not verify; not activated"
    prev=$(basename "$(readlink "$ACTIVE" 2>/dev/null || echo none)")
    switch_to "$ARG"
    trap - ERR; echo "TOOLS ROLLED BACK: $prev -> $ARG"; echo "  to undo: sudo bash $ACTIVE/install_tools.sh rollback $prev"; exit 0;;
  install) ;;
  *) echo "usage: $0 install <commit> | rollback <version> | verify | status"; exit 2;;
esac

# ---- install ------------------------------------------------------------------------------------
need_root
[[ "$ARG" =~ ^[0-9a-f]{40}$ ]] || fail "commit must be the full 40-character SHA"
ID=${ARG:0:12}
umask 022
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 HOME=$T
git clone -q --bare "$SOURCE" "$T/src.git" || fail "cannot fetch $SOURCE"
git --git-dir="$T/src.git" cat-file -e "$ARG^{commit}" 2>/dev/null || fail "commit $ARG is not in $SOURCE"
git --git-dir="$T/src.git" merge-base --is-ancestor "$ARG" refs/heads/main || fail "commit $ARG is not on main"
mkdir "$T/x" && git --git-dir="$T/src.git" archive "$ARG" ops/release server/systemd | tar -x -C "$T/x" --no-same-owner
# install the tools this commit's installer lists, not this installer's (tools_of)
TOOLS=$(tools_of "$T/x/ops/release/install_tools.sh") || fail "commit $ARG: no readable tool list in its install_tools.sh"

# the parents of the install location must already be root's alone
python3 -I "$T/x/ops/release/trust_check.py" --uid "$OWNER" --top "$TOP" "$(dirname "$BASE")" \
  || fail "$(dirname "$BASE") is not a trusted location"
[ -e "$BASE" ] || { mkdir -m 0755 "$BASE"; $CHOWN "$OWNER:$OWNER" "$BASE"; }
[ -d "$VERSIONS" ] || { mkdir -m 0755 "$VERSIONS"; $CHOWN "$OWNER:$OWNER" "$VERSIONS"; }
python3 -I "$T/x/ops/release/trust_check.py" --uid "$OWNER" --top "$TOP" "$BASE" "$VERSIONS" \
  || fail "$BASE is not a trusted location"

NEW=$VERSIONS/.incoming-$ID-$$
rm -rf -- "$NEW"; mkdir -m 0755 "$NEW" "$NEW/systemd"
for f in $TOOLS; do
  [ -f "$T/x/ops/release/$f" ] && [ ! -L "$T/x/ops/release/$f" ] || { rm -rf -- "$NEW"; fail "commit $ARG has no ops/release/$f"; }
  install -m 0755 "$T/x/ops/release/$f" "$NEW/$f"
done
for f in $DATA_FILES; do
  [ -f "$T/x/ops/release/$f" ] && [ ! -L "$T/x/ops/release/$f" ] || { rm -rf -- "$NEW"; fail "commit $ARG has no ops/release/$f"; }
  install -m 0644 "$T/x/ops/release/$f" "$NEW/$f"
done
[ -z "$(find "$T/x/server/systemd" ! -type f ! -type d -print -quit)" ] || { rm -rf -- "$NEW"; fail "server/systemd holds a symlink or special file"; }
(cd "$T/x/server/systemd" && find . -type d -printf '%P\n' | while IFS= read -r d; do [ -z "$d" ] || mkdir -m 0755 "$NEW/systemd/$d"; done
 find . -type f -printf '%P\n' | while IFS= read -r f; do install -m 0644 "$f" "$NEW/systemd/$f"; done)
{ echo "commit=$ARG"; echo "source=$SOURCE"; echo "installed_utc=$(date -u +%FT%TZ)"
  (cd "$NEW" && find . -type f ! -name MANIFEST -printf '%P\n' | sort | while IFS= read -r f; do echo "sha256 $(sha256sum < "$f" | cut -d' ' -f1) $f"; done)
} > "$NEW/MANIFEST"
chmod 0644 "$NEW/MANIFEST"
$CHOWN -R "$OWNER:$OWNER" "$NEW"
verify_version "$NEW" || { rm -rf -- "$NEW"; fail "the new version does not verify; nothing changed"; }

PREV=$(basename "$(readlink "$ACTIVE" 2>/dev/null || echo none)")
if [ -d "$VERSIONS/$ID" ]; then
  # Same commit installed before: keep the verified copy, unless its files differ.
  if diff -q <(grep '^sha256 ' "$NEW/MANIFEST") <(grep '^sha256 ' "$VERSIONS/$ID/MANIFEST") >/dev/null \
     && verify_version "$VERSIONS/$ID" >/dev/null; then
    rm -rf -- "$NEW"
  else
    rm -rf -- "$NEW"; fail "tools/$ID exists but does not match commit $ARG; inspect it before reinstalling"
  fi
else
  mv -T "$NEW" "$VERSIONS/$ID"
fi
if [ "$PREV" = "$ID" ]; then
  trap - ERR; echo "TOOLS UNCHANGED: $ACTIVE already -> tools/$ID (commit $ARG)"; exit 0
fi
switch_to "$ID"
verify_version "$VERSIONS/$ID" >/dev/null || fail "post-switch verification failed"
prune "$PREV"
trap - ERR
echo "----- TOOLS INSTALLED -----"
echo "  active:   $ACTIVE -> tools/$ID (commit $ARG)"
echo "  previous: ${PREV}"
echo "  source:   $SOURCE"
[ "$PREV" = none ] || echo "  to go back: sudo bash $ACTIVE/install_tools.sh rollback $PREV"
