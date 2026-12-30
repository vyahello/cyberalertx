# CyberAlertX operations reference

How to run production: everyday checks, releases, rollback, storage, backups,
publishing on Telegram and Threads, recovery and the sitemap. The system itself is
described in [architecture.md](../architecture.md). The Stage C documents in
`docs/release/` are the historical record of how this layout was introduced
([docs index](../README.md)).

| I need to… | Go to |
|---|---|
| check that everything works | [Everyday checks](#everyday-checks) |
| release a change, or go back | [§3 Build](#3-build-a-release-no-production-effect), [§4 Switch](#4-switch-and-roll-back) |
| stop posting now | [§7 Telegram and Threads](#7-telegram-and-threads) |
| restore data | [§6 Backups](#6-backups) |
| fix something broken | [§9 Recovery](#9-recovery) |

**Paths.** Host locations are written as placeholders. `$APP_ROOT` holds the
releases and `current`. `$APP_HOME` holds `.env` and the persistent `data/`.
`$BACKUPS` holds the backups. The actual values are recorded on the host, not in
this repository. One path is fixed: the privileged release tools,

    OPS_TOOLS=/usr/local/lib/cyberalertx/stagec-tools

**Tracked vs host-only.** Everything under `ops/release/` and `server/` is
version-controlled; root runs only the installed, root-owned copies:

| Tracked in Git | Installed on the host as | Purpose |
|---|---|---|
| `ops/release/release_switch.sh` | `$OPS_TOOLS/release_switch.sh` | make a release active (forward or back) |
| `ops/release/switch_when_idle.sh` | `$OPS_TOOLS/switch_when_idle.sh` | wait for idle writers, then switch |
| `ops/release/finalize_release.py` | `$OPS_TOOLS/finalize_release.py` | finalize a built release (staging caches removed, references checked); the switch's reference check |
| `ops/release/api_json_reads.sh`, `api-json-backend.env` | `$OPS_TOOLS/` | JSON-only API override (recovery) and the env file its drop-in loads |
| `ops/release/telegram_activate.sh` | `$OPS_TOOLS/` | Telegram activate / emergency stop / check (§7) |
| `ops/release/threads_tokens_timer.sh` | `$OPS_TOOLS/` | Threads token maintenance timer |
| `ops/release/sitemap_timer.sh` | `$OPS_TOOLS/` | hourly sitemap rebuild timer (§10) |
| `ops/release/o35_units.sh` | `$OPS_TOOLS/` | analytics + held Telegram on `current` (applied) |
| `ops/release/verify_release.py`, `settings_check.py`, `loadenv.sh` | `$OPS_TOOLS/` | provenance check, resolved settings, safe `.env` loader |
| `ops/release/trust_check.py`, `install_tools.sh` | `$OPS_TOOLS/` | ownership guard; the installer |
| `server/systemd/*` | `$OPS_TOOLS/systemd/` → `/etc/systemd/system/` | units, timers, the Telegram hold drop-in (installed by the scripts above from the tools' copy) |
| `server/backup.sh` | `/usr/local/bin/cax-backup` (cron 03:00) | daily `data/` archive and Postgres dump |
| `ops/postgres/compose.yaml`, `use_local_db.sh` | run from the checkout, no root | the database container; point `.env` at it, or back (§5) |

Host-only (never in Git): `$APP_HOME/.env`, `$APP_ROOT/postgres.env`, `/etc/cron.d/cax-backup`, TLS keys.
The Stage C one-off scripts (`c5_*`, `c7_*`, `c9_*`, `d1_switch.sh`,
`release_rollback.sh`) are superseded and kept only in the backups.

### Everyday checks

The admin overview at `/admin/` answers most questions: what is running, what
needs attention, what was posted today. From a shell, none of these commands
changes anything:

```bash
# services, failed units, next timer runs, database
systemctl is-active cyberalertx-api cyberalertx-run cyberalertx-frontend
systemctl --failed | grep cyberalertx || echo "no failed units"
systemctl list-timers | grep cyberalertx
docker inspect -f '{{.State.Health.Status}}' cyberalertx-postgres

# does each home page show the newest story? (a service can be up while a page is old)
for l in en ua; do
  ID=$(curl -s "http://127.0.0.1:8000/posts?language=$l&limit=1" \
       | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["id"])')
  curl -s "https://cyberalertx.com/$l" | grep -q "$ID" && echo "$l: current" || echo "$l: BEHIND"
done

# publishing, storage and last night's backup
cd $APP_ROOT/current && . ops/release/loadenv.sh && loadenv $APP_HOME/.env
venv/bin/python -m cyberalertx.tools.publish status
venv/bin/python -m cyberalertx.tools.threads status
venv/bin/python -m cyberalertx.tools.compare_storage      # both "not in" lines must be 0
ls -t $BACKUPS | grep -E '^(data|pg)-' | head -2
```

`BEHIND` is normal for a minute or two after a new brief. If it stays, see §9.

**Alerts.** With `CYBERALERTX_ALERT_CHAT_ID` in `.env`, the API sends the red items
of the overview to that Telegram chat
([ADMIN_DASHBOARD.md](../admin/ADMIN_DASHBOARD.md)). Unset means no alerts.

### Privileged release tools

Root runs these scripts, so nobody but root may be able to change what they
run. `install_tools.sh` keeps one root-owned copy per approved commit:

```
/usr/local/lib/cyberalertx/                     root:root 0755 (every parent up to / too)
  tools/<commit-12>/                            root:root 0755, files 0755 / 0644, no symlinks
    release_switch.sh … install_tools.sh        the tools listed above
    api-json-backend.env  systemd/  MANIFEST    env override, unit templates, sha256 of every file
  stagec-tools -> tools/<commit-12>             root-owned link: the active version ($OPS_TOOLS)
/run/cyberalertx-release/release-switch.lock    root 0700 (the switch lock; was in $APP_ROOT)
```

Every root-run script first checks itself with `trust_check.py`: the script, every
file beside it, the link it was reached through and every parent directory must
be root's and writable by no one else. A copy anywhere else (a checkout, a
release, a home directory) prints `REFUSED … run the installed copy` and stops,
also for the read-only `check` modes.

The installer never reads a user-writable checkout: as root it clones the
canonical repository into a private temporary directory, requires the commit
to be on `main`, builds the new version beside the active one, verifies it
(ownership, modes, parents, no symlinks or special files, manifest both ways,
syntax) and only then switches the link with one atomic rename. Any failure
leaves the active tools exactly as they were; installing the active commit again
changes nothing. The newest 3 versions plus the active and previous one are kept.

Install or update to a reviewed commit on `main` (no service is restarted; the
tools only run when an operator starts them):

```bash
SHA=<full 40-character commit on main>
sudo bash $OPS_TOOLS/install_tools.sh install $SHA     # prints the previous version and the rollback command
bash $OPS_TOOLS/install_tools.sh verify                 # TOOLS VERIFIED …; read-only, no sudo
bash $OPS_TOOLS/install_tools.sh status                 # installed versions and the active one
sudo bash $OPS_TOOLS/install_tools.sh rollback <commit-12>   # back to an installed version
```

First install (no installed copy yet), as root, fetching the installer the same
way it fetches everything else:

```bash
sudo bash -c 'set -euo pipefail; SHA=<full commit on main>; T=$(mktemp -d); trap "rm -rf $T" EXIT
  GIT_CONFIG_NOSYSTEM=1 HOME=$T git clone -q --bare https://github.com/vyahello/cyberalertx.git $T/src.git
  git --git-dir=$T/src.git archive $SHA ops/release/install_tools.sh | tar -x -C $T
  bash $T/ops/release/install_tools.sh install $SHA'
```

Install the tools at the commit of the release being activated before running
`telegram_activate.sh`, `threads_tokens_timer.sh`, `sitemap_timer.sh` or `o35_units.sh`: the unit
templates they install come from `$OPS_TOOLS/systemd`. A version holds the tools
its own commit's `install_tools.sh` lists, so a commit that adds a tool installs
it even when an older installer runs (since O93; the 07e08eb installer did not).
`release_switch.sh` needs `finalize_release.py` next to it and refuses to switch
without it. Releases kept for rollback that were finalized before O80 still hold
their staging caches and are refused by the reference check until
`python3 -I $OPS_TOOLS/finalize_release.py sanitize $APP_ROOT/releases/<id>`
removes them (never on the active release).

## 1. Layout

```
$APP_HOME/                       canonical git checkout of GitHub main (development only)
$APP_HOME/.env                   production environment, mode 600 — never in a release, never in Git
$APP_HOME/data/                  persistent data (JSON stores, media, analytics) — shared by every release
$APP_ROOT/releases/<id>/ immutable releases: git archive of one commit + venv + frontend build
    RELEASE                          provenance: commit, tree, archive/lock hashes, versions, test results
    data -> $APP_HOME/data       symlink, never a copy
$APP_ROOT/current        symlink to the active release (switched atomically)
$APP_ROOT/staging/<id>/  build-time data snapshot and logs for that release
$BACKUPS/                   daily data archives + per-change backup directories
```

Release ids are `YYYYMMDD-HHMM-<short sha>`. Code resolves `data/` through its
own release directory (`cyberalertx/config.py` uses `Path(__file__).resolve()`),
so `current/data` is the live data. A release directory has no `.env` on its
search path, so code started from it never auto-loads the checkout's `.env`;
the units pass `EnvironmentFile=$APP_HOME/.env`, and shells use
`. ops/release/loadenv.sh && loadenv $APP_HOME/.env` (**never** `source .env`:
an unquoted value aborts the parse and later variables silently stay unset).

## 2. Four different operations

| Operation | What changes | Tool | Restarts |
|---|---|---|---|
| **Build a release** | a new directory under `releases/` | §3 (commands) | none |
| **Switch the active release** | the `current` symlink | `switch_when_idle.sh` → `release_switch.sh` | api, frontend, run |
| **Roll back** | the same switch, to an earlier release id | `release_switch.sh <earlier id>` | api, frontend, run |
| **Database migration** | Postgres schema | `python -m cyberalertx.tools.pg_migrate`, run by hand from the release, separately authorized | none |

The switch scripts never build, migrate, edit `.env`, touch units or timers,
or enable publishing. `generate` (timer) picks up `current` at its next run.

## 3. Build a release (no production effect)

From a reviewed commit of `main` whose CI passed. Staging ports 8190/3190 must be free.

```bash
SHA=<40-char commit>; ID=$(date +%Y%m%d-%H%M)-${SHA:0:7}
R=$APP_ROOT/releases/$ID; SNAP=$APP_ROOT/staging/$ID
mkdir -p $R && git -C $APP_HOME archive $SHA | tar -x -C $R
python3 -I $OPS_TOOLS/verify_release.py $R $APP_HOME $SHA        # 0 mismatched, exit 0
python3 -m venv $R/venv && $R/venv/bin/pip install -q --upgrade pip \
  && $R/venv/bin/pip install -q -r $R/requirements.lock && $R/venv/bin/pip check
# data snapshot for prerendering (the release reads it until it is linked to live data)
mkdir -p $SNAP/data && cp -a $APP_HOME/data/{items.json,threat_posts.json,media} $SNAP/data/ && ln -s $SNAP/data $R/data
# (without the images setting, Ukrainian pages on staging show the English pictures)
(cd $R && env -i HOME=$HOME PATH=/usr/bin:/bin CYBERALERTX_STORAGE_BACKEND=json CYBERALERTX_MEDIA_LOCALIZED_IMAGES=1 \
   venv/bin/python -m cyberalertx.main serve --host 127.0.0.1 --port 8190 > $SNAP/api.log 2>&1 &)
cp -a $APP_HOME/frontend/.env.production $R/frontend/.env.production
(cd $R/frontend && npm ci --no-audit --no-fund && API_URL=http://127.0.0.1:8190 NEXT_TELEMETRY_DISABLED=1 npm run build) > $SNAP/build.log 2>&1
# verify inside the release
(cd $R && env -i HOME=$HOME PATH=/usr/bin:/bin venv/bin/python -m pytest -q -p no:cacheprovider | tail -1)
(cd $R && venv/bin/python -m mypy | tail -1); (cd $R/frontend && npm run -s type-check && npm audit --omit=dev | tail -1)
(cd $R/frontend && npm run -s test:unit | tail -1)   # browserless; writes its output to the temp dir, not the release
# pages on 3190 against the staging API, then stop both (only processes whose cwd is inside $R)
# finalize: remove staging's runtime caches, link live data, check references, record provenance,
# protect code, verify. It refuses while anything still runs inside $R; on any failure it leaves
# no RELEASE file, so the release cannot be switched to.
python3 -I $OPS_TOOLS/finalize_release.py finalize $R --app-home $APP_HOME --commit $SHA \
  --ci "<CI run URL> success"                                     # ends with FINALIZED <id>
```

**Staging caches never ship (O80).** Exercising the release on staging makes
`next start` write Next.js's *runtime* caches inside the release:
`frontend/.next/server/route-cache/` (rendered pages and route bodies, read
before the build's own prerendered pages) and `frontend/.next/cache/fetch-cache/`
(fetches of the staging API). On 2 Dec 2026 a page cached on staging named an
image only the staging snapshot had drawn; production served it until it
revalidated. `finalize_release.py` removes exactly those two directories and
keeps the build output (`.next/server/app` prerendered pages, chunks, manifests,
`.next/static`, the compiler caches `cache/webpack` and `cache/swc`). Its
reference check then fails the release on:

* a staging address: `127.0.0.1`, `localhost`, `0.0.0.0` or `[::1]` with port
  8190, 3190 or 3191, or a path under `$APP_ROOT/staging/`, anywhere Next serves
  or reads at run time (`.next/server`, `.next/static`, a remaining fetch cache,
  `frontend/.env.production`);
* an illustration (`/media/<id>/`) the production media store has never
  recorded. An id production has recorded but cannot serve right now (pending or
  failed) is listed and allowed: the media pipeline redraws it and the page
  revalidates.

Source links, Telegram/Threads links and the production API default
(`localhost:8000`) are ordinary content and pass. The output names the file and
the reference, never the surrounding text. `release_switch.sh` runs the same
check (read-only) on every target, so a release finalized another way, or an
old release with staging caches, is refused before anything is switched; the
refusal prints the fix (`finalize_release.py sanitize <release dir>` for a
release that is not active).

The 5 Nov 2026 cutover followed exactly these steps
([release record](../release/RELEASE_2026-11-05.md)).

## 4. Switch (and roll back)

1. **Backup first** (§6): `threat_posts.json`, `items.json`, the current
   `RELEASE`, unit files and drop-ins, `.env` hash + mode (never its contents),
   and a `pg_dump -t public.threat_posts` when Postgres is in use.
2. `sudo bash $OPS_TOOLS/switch_when_idle.sh <release-id>`
   * waits up to 10 min for `generate` to be inactive and no ingest cycle to be
     running; fails closed (exit 3, nothing switched) if they stay busy or their
     state cannot be read; never stops a writer;
   * then `release_switch.sh`: preflight (commit recorded, venv, frontend
     build, `data` link, units on `current`, `finalize_release.py check`), lock against concurrent switches,
     atomic `current` switch (lock in `/run/cyberalertx-release`, root only), restart api/frontend/run, wait for `/healthz` and
     `/en` = 200. Output names the previous and the new release, both commits,
     the health result and the command to go back. After a healthy switch it
     prunes old releases: it keeps the newest `RELEASE_KEEP` (default 3) plus
     the active and the previous release, and removes the rest.
3. Verify: `readlink $APP_ROOT/current`; each service's
   `readlink /proc/<MainPID>/cwd`; EN/UA feeds; journals since the switch.
4. **Rollback** = `sudo bash $OPS_TOOLS/release_switch.sh <previous-id>`
   (the previous release is always kept; older ones beyond the newest
   `RELEASE_KEEP`, default 3, are pruned after each healthy switch, so set
   `RELEASE_KEEP` higher if you need a deeper rollback history). If a switch fails its health check,
   `current` is left on the new release and the exact switch-back command is
   printed: run it.

## 5. Storage and consistency

* **JSON is authoritative** (`data/items.json`, `data/threat_posts.json`).
  With `CYBERALERTX_STORAGE_BACKEND=dual` (production) every write also goes
  to Postgres (shadow; editorial decisions use a strict write that reports a
  Postgres failure).
* **Reads (O27):** JSON first. A JSON miss is answered from an in-memory
  index of the keys Postgres holds (one keys query, refreshed in the
  background every `CYBERALERTX_PG_INDEX_TTL_SECONDS`, default 60) plus one
  batch load of posts only Postgres has. Feed requests make no Postgres
  queries; an article older than the newest 200 and the sitemap read the archive.
  Journal: one `PG key index loaded: N keys, P only in PG` line per process.
* **Postgres is the article archive.** `items.json` keeps the newest 200
  stories; every older one exists only in Postgres `news_items`. Without it, old
  article pages answer 503 and the sitemap keeps its last good copy; the home
  page and recent articles are unaffected.
* **Where it runs (O110):** on this host, container `cyberalertx-postgres`
  (`ops/postgres/compose.yaml`, PostgreSQL 17, `127.0.0.1:5442`, volume
  `cyberalertx-pgdata`, starts with Docker). The app re-reads the whole archive
  and the key index all day, about 1 GB a day over a network, so do not move it
  to a host with metered egress without changing that first.
  `use_local_db.sh apply` points `.env` at it and syncs from JSON, `sync` only
  syncs, `revert` restores the previous URL; then restart api and run.
* **Connections (O36):** `connect_timeout` 10 s (`CYBERALERTX_PG_CONNECT_TIMEOUT_S`;
  0 = libpq default). Pool: 2 + 8 overflow, pre-ping, recycle 30 min. A dead
  database costs a writer at most the timeout per attempt; the API's first
  feed read waits at most 2 s for the index, later reads never wait.
* **Re-sync (O28):** `python -m cyberalertx.tools.import_ai_cache_to_postgres
  --dry-run` (read-only plan) then without `--dry-run` copies JSON → Postgres,
  writes only differing rows, verifies, never deletes and never writes JSON.
  Runbook: [O28_RECONCILIATION_RUNBOOK.md](../release/O28_RECONCILIATION_RUNBOOK.md).
  A dry run on the live file must show `insert 0, update 0`.
* Migrations live in `cyberalertx/storage/pg/migrations/` (001–005 applied in
  production). Never run them from a switch; never re-run 005.

## 6. Backups

| What | Where | Made by |
|---|---|---|
| `data/` daily archive (14 days kept) | `$BACKUPS/data-YYYYMMDD-HHMMSS.tar.gz` | cron 03:00 `cax-backup` (`server/backup.sh`) |
| Per-change backups (cutover, unit migration) | `$BACKUPS/<change>-<timestamp>/`, mode 700, `SHA256SUMS` | the operator / `o35_units.sh` |
| Repository refs before consolidation | `$BACKUPS/repo-consolidation-20261104-2235/` | 4 Nov 2026 |
| Postgres daily dump (14 days kept) | `$BACKUPS/pg-YYYYMMDD-HHMMSS.dump` | cron 03:00 `cax-backup` |
| Last copy of the former Supabase database, 27 Dec 2026 | `$BACKUPS/supabase/` | operator |

**All of these are on the production server.** Losing the server loses them too, so
copy the newest `data-*` and `pg-*` files elsewhere from time to time. They contain
visitor data: keep them private.

**Restore the data directory:**

```bash
sudo systemctl stop cyberalertx-api cyberalertx-frontend cyberalertx-run
sudo systemctl stop cyberalertx-generate.timer cyberalertx-telegram.timer cyberalertx-sitemap.timer
cd $APP_HOME && mv data data.before-restore && tar xzf $BACKUPS/data-<date>.tar.gz
sudo systemctl start cyberalertx-api cyberalertx-frontend cyberalertx-run
sudo systemctl start cyberalertx-generate.timer cyberalertx-sitemap.timer
```

Start `cyberalertx-telegram.timer` last, after reading `tools.publish status`: an
older archive does not know the posts sent since it was made, and could send them
again. `telegram_activate.sh activate` (§7) cancels everything published before now.

**Restore the database** (replaces its contents, then adds newer rows from JSON):

```bash
docker exec -i cyberalertx-postgres pg_restore -U cyberalertx -d cyberalertx \
  --no-owner --clean --if-exists < $BACKUPS/pg-<date>.dump
bash $APP_HOME/ops/postgres/use_local_db.sh sync
```

Verify a backup directory with `(cd <dir> && sha256sum -c SHA256SUMS)` and a
dump with `pg_restore -l <dump>`. Never delete backups or old releases as part
of a change.

## 7. Telegram and Threads

**Scheduling.** `cyberalertx-telegram.timer` (10 runs a day, at :15 past
00, 06, 08 … 22, server time, Europe/Kyiv) starts `cyberalertx-telegram.service`.
The service runs `tools.publish cycle --send --limit 1` from `current`: it plans
jobs, imports the publish ledger and sends at most one post per channel, inside a
48 h window. In spite of its name, this one unit serves **both Telegram and
Threads**.
Job ids are deterministic and the ledger is checked before every send, so a
re-run cannot post twice.

**The hold is the emergency control.** The drop-in `stage-c-hold.conf`
(`ConditionPathExists=$APP_ROOT/STAGE_D_AUTHORIZED`) stays
installed permanently. While the marker exists, runs proceed. Remove it and every
run is skipped without an error, for Telegram and Threads alike.

| Action | Command |
|---|---|
| Status, read-only | `sudo bash $OPS_TOOLS/telegram_activate.sh check` |
| **Emergency stop** | `sudo bash $OPS_TOOLS/telegram_activate.sh deactivate` (removes the marker, disables the timer) |
| Activate / resume | `sudo bash $OPS_TOOLS/telegram_activate.sh activate` |

`activate` runs these steps in order and stops at the first failure:
1. preflight on the active release;
2. read-only Bot API check (`check-telegram`: bot identity, each channel
   reachable, bot is an administrator allowed to post; nothing is sent);
3. a media run, so current stories have their illustration;
4. backup of the units, ledger and job store to
   `$BACKUPS/telegram-activation-*`;
5. installs the tracked units;
6. **baseline**: cancels the Telegram jobs of every article published before
   now, so there is no backlog and no replay;
7. creates the marker and enables the existing timer.

**Activation cutoff.** The time the marker was created is the cutoff: an
article published before it is never sent, even when its edition is finished
later. Planning records such a job as cancelled, each run cancels queued ones,
and the send step refuses as a last guard. `CYBERALERTX_TELEGRAM_ACTIVATED_AT`
(ISO-8601) overrides the marker time.

If the bot check or the media run fails, nothing has changed yet. The first
scheduled run is the live verification; no test message is ever sent. To
resume after a long stop, run `activate` again: its baseline cancels whatever
accumulated meanwhile.

```bash
journalctl -u cyberalertx-telegram -n 50 --no-pager          # last runs
cd $APP_ROOT/current && . ops/release/loadenv.sh && loadenv $APP_HOME/.env
venv/bin/python -m cyberalertx.tools.publish status           # jobs by state
venv/bin/python -m cyberalertx.tools.publish pending          # what is due next
```

**Message format.** Each post is a photo (the story illustration, the same
asset as the website) with a caption and one inline button to the article.
Structure, accuracy rules and a measured before/after comparison:
[editorial/TELEGRAM_FORMAT.md](../editorial/TELEGRAM_FORMAT.md).

**A post without its image waits without blocking.** Telegram and Threads post
only with the story's own illustration (for a UA edition, its Ukrainian image).
A post whose image does not exist yet is not claimed: it stays queued, spends no
attempt, and the run's slot goes to the next ready post of that channel. It goes
once its image exists, or expires with the publication window (48 h). The run
report lists it under `deferred` ("waiting for the story's illustration (not
claimed)"). Every scene has Ukrainian words (`LOCALIZED_SCENES` in
`cyberalertx/media/v4/labels.py`), and the hourly media run draws a missing UA
image by itself (`localized` in its report). To do it at once:
`PYTHONPATH=. venv/bin/python -m cyberalertx.tools.media localize` (dry run),
then `--apply`.

**Threads** publishes to `@cyberalertx` and `@cyberalertx_ua` in the same runs,
since 19 Nov 2026. `THREADS_ENABLED=0` in `.env` turns off Threads only, from the
next run; Telegram continues. The limit is one post per account per run and
`THREADS_DAILY_LIMIT` (3) in 24 hours. The text comes from Claude, so a run can take
a few minutes, and Threads posts wait when Claude is not available. Tokens are
renewed by the daily `cyberalertx-threads-tokens` timer. Setup, tokens and rules:
[THREADS_SETUP.md](../threads/THREADS_SETUP.md).

Resolved flags,
including `review_mode` (production: `flag`):
`cd $APP_ROOT/current && . ops/release/loadenv.sh && loadenv $APP_HOME/.env && PYTHONPATH=. venv/bin/python ops/release/settings_check.py`.

## 8. Services

| Unit | Restarted by a switch | Notes |
|---|---|---|
| `cyberalertx-api` | yes | FastAPI :8000; also `/admin`, sitemap refresh and operator alerts |
| `cyberalertx-frontend` | yes | Next.js :3000 |
| `cyberalertx-run` | yes | ingest every 30 min |
| `cyberalertx-generate` | no (timer, hourly) | then the media run (illustrations); next run uses the new `current`. A failing edition backs off (below) |
| `cyberalertx-sitemap` | no (timer, hourly :20) | `tools.sitemap build` after generate; reads only, never renders or publishes (§10) |
| `cyberalertx-threads-tokens` | no (timer, daily 04:40) | Threads token verify + refresh, independent of publishing; never posts ([THREADS_SETUP.md](../threads/THREADS_SETUP.md)). Then the daily channel snapshot (§10) |
| `cyberalertx-analytics` | no (timer, 03:00) | visitor statistics from the nginx log; does not read `.env` |
| `cyberalertx-telegram` | no (timer, 10/day) | Telegram and Threads; hold marker = on/off switch (§7) |
| `cyberalertx-postgres` | no (Docker container) | PostgreSQL 17 on 127.0.0.1:5442; starts with Docker (§5) |

**Generate order.** `generate --limit 1` renders one story per run: of the
stories that still lack an edition, those inside the publish window (48 h,
`CYBERALERTX_PUBLISH_WINDOW_HOURS`) come first, and within each group the most
important (threat, then actionability, then recency). Duplicates, out_of_scope
stories and needs_review stories with only a weak security signal are not
rendered; a `relevance-override` to in_scope lets one through. The journal
counts them (`skipped N out_of_scope`, `skipped N weak-signal needs_review`).

**Generate backoff.** An edition whose AI render fails (validation or provider
error; nothing is cached) waits before it is tried again, and the hour goes to
the next story: 6 h after the first failure, 12 h after the second, 24 h after
the third; after the fourth there is no automatic retry. A success clears it.
Frequency and the one-story limit are unchanged. State: `$APP_HOME/data/ai_render_backoff.json`
(fingerprint, locale, counts, times, short reason; entries untried for 14 days
are dropped). The journal names each failure and its next try:

```bash
journalctl -u cyberalertx-generate --since today | grep -E "not rendered|backoff_waiting"
python3 -m json.tool $APP_HOME/data/ai_render_backoff.json
# retry everything now (after fixing the cause), from current, as cax:
PYTHONPATH=. venv/bin/python -m cyberalertx.main generate --limit 1 --use-llm --ignore-backoff
```

Offline runs (no `--use-llm`) and `--refresh` neither read nor write it.

## 9. Recovery

| Symptom | Action |
|---|---|
| New release unhealthy after a switch | `sudo bash $OPS_TOOLS/release_switch.sh <previous-id>` (printed by the failed switch) |
| Dual-mode API slow, `PG key index load failed`, feeds empty | `sudo bash $OPS_TOOLS/api_json_reads.sh apply` (JSON-only API, restarts only the API); diagnose; re-sync (§5) before `revert` |
| Postgres unreachable (old articles answer 503, writers log `dual-write: PG … FAILED`) | `docker ps -a --filter name=cyberalertx-postgres`, `docker logs --tail 50 cyberalertx-postgres`, then `docker start cyberalertx-postgres`. The home page and recent articles keep working. Afterwards `bash $APP_HOME/ops/postgres/use_local_db.sh sync` |
| A home page stays `BEHIND` while articles and channels continue | the page refresh is failing, usually because the feed takes longer than the site's 5 s limit: `time curl -s 'http://127.0.0.1:8000/posts?language=en&limit=120' -o /dev/null` and `journalctl -u cyberalertx-frontend -n 50` (O109) |
| Images appear slowly or not at all | finished sizes are kept in `~/.cache/cyberalertx/media` (safe to delete; not in the backup). Check that the app user can write there and the disk is not full, then `cd $APP_ROOT/current && venv/bin/python -m cyberalertx.tools.media warm` prepares the newest 300 |
| No new briefs, or no Threads posts | `journalctl -u cyberalertx-generate --since today`; look for `timed out`, a usage limit or `Not logged in`. The Claude CLI must be logged in as the app user. Model and effort are pinned in code (O107, O108) |
| `threat_posts.json` unreadable | readers fail closed (no stale Postgres fallback); writes refuse; restore the file from the newest backup |
| A feed keeps failing (e.g. CISA `http_403`) | `/admin/sources` shows `Fetch failing: <error>`; the source backs off (30 min doubling, max 24 h for refusals, 6 h for transient errors) and recovers by itself |

## 10. Sitemap, archive and growth measurement

**Archive.** `items.json` keeps the newest `CYBERALERTX_MAX_ITEMS` (200) stories.
Older stories are read from Postgres `news_items` (never pruned): `/posts/<id>`
serves them in the editions that were published (a cached, publicly visible AI
render; no rule-based placeholder), and the sitemap lists them. The feed is
unchanged. If Postgres cannot be read, an archived id answers **503**
(retry), never a false 404. Under the JSON-only override (§9) the API does not
read the archive at all: archived ids answer 503 until the override is reverted.

**Sitemap.** Built by the API (`cyberalertx/seo/sitemap.py`), stored in
`$APP_HOME/data/seo/`, served by the frontend's `/sitemap.xml` route:

- `cyberalertx-sitemap.timer` rebuilds it every hour at :20, after generate, so a
  story rendered this hour is listed 20-30 minutes later. Install or remove:
  `sudo bash $OPS_TOOLS/sitemap_timer.sh install|uninstall|check`. A refused
  build fails the unit and keeps the stored copy.
- Independently, the API rebuilds a stored copy older than an hour in the
  background when one is requested.
- `lastmod` of an article URL is the time its own edition last changed: the
  latest of the story's publication, the edition's AI render (`rendered_at`,
  recorded since Growth Phase 1.2; older renders have none) and an editor's
  review, never in the future. The EN and UA editions of a story can differ.
  Home and topic pages carry the newest article's.
- A new copy replaces it only if it passes every check:
  - a complete inventory;
  - XML that parses;
  - a URL count that matches the inventory;
  - unique URLs, every hreflang alternate itself listed;
  - no drop of more than 20% in article URLs.
- A refused build keeps the stored copy and records why in `last_attempt.json`.
- Only when no valid copy has ever been built does `/sitemap.xml` answer 503
  (`Retry-After`, `no-store`).
- The frontend route serves a copy only if it arrived whole
  (`lib/sitemapProxy.ts`, O86). The transfer must have finished, and these
  must match what the API declared:
  - `Content-Length`;
  - the closing `</urlset>`;
  - `X-Sitemap-Urls`;
  - `X-Sitemap-Sha256`.

  Any failure answers 503 with `Retry-After: 300` and `no-store`. The reason is
  in the `X-Sitemap-Error` response header and the frontend log:
  - temporary failures: `upstream_timeout`, `upstream_unreachable`,
    `transfer_interrupted`, `length_mismatch`, `truncated`, `count_mismatch`,
    `checksum_mismatch`, `not_a_sitemap`, `upstream_error`;
  - the API's own state: `api_unavailable`, with the API's reason in its log
    line.

```
curl -s http://127.0.0.1:8000/seo/sitemap/status | python3 -m json.tool   # stored copy, age, last attempt
cd $APP_ROOT/current && . ops/release/loadenv.sh && loadenv $APP_HOME/.env
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap status
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap build --dry-run  # build and check, store nothing
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap build            # build, check, store
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap build --allow-drop   # accept an intended large drop
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap verify           # API copy == paginated inventory
PYTHONPATH=. venv/bin/python -m cyberalertx.tools.sitemap verify --site https://cyberalertx.com   # the public copy
```

`CYBERALERTX_SITEMAP_MAX_DROP` (default `0.2`) sets the drop threshold.

- **The inventory.** It is also what the sitemap is built from:
  `GET /seo/inventory?cursor=&limit=&locale=&snapshot=`, paginated. Pass the
  first page's `snapshot` on later pages: if the inventory changed in
  between, the API answers 409 instead of mixing two inventories.
- **`verify`.** It reads every page that way (`seo/inventory_client.py`) and
  compares the result with the sitemap, URL by URL. It exits 1 on any
  difference, or if the inventory cannot be read whole.
- **Loopback only.** nginx does not route `/seo/*` or `/internal/*`.

**Missing editions.** An article URL in an edition the story does not exist in
(a Ukrainian-sourced story at `/en/...`), an unknown or withheld id answers
**404** with `noindex` and no canonical. The page links to the edition that
exists. The header's language switch shows a missing edition as unavailable
instead of linking to it. No `loading.tsx` may sit above the article route:
a loading boundary turns these 404s back into soft 404s (status 200).

**One snapshot per article page (O89).** An article's head, body and edition
switch all come from one read of `/posts/{id}` per render (`getArticle` in
`lib/article.ts`). Nothing on the article page may fetch the post another way.

- The API's `revision` (a hash of its answer) is written into the head
  (`<meta name="cax-article-revision">`) and the body
  (`<main data-article-revision>`). The two must always be equal.

**Article 404s are never served stale (O89).** Next 15 regenerates a stale
ISR entry in the background with the response that is serving the stale
copy, after setting its status from that copy. When the stale copy is a 404
and the edition now exists (a UA render arrived), the regenerated page gets
a not-found head: a bare `noindex`, the layout's title, and no canonical or
hreflang. That head is cached over the real article until the next
regeneration. Next 15.5.29 behaves the same way.

- **The workaround.** When the article page renders a missing edition, it
  records the path (`lib/missingEditions.ts`). About 1.5 s later the server
  POSTs to its own `/internal/missing-editions` over loopback, and that
  handler runs `revalidatePath` on each recorded path.
- **Why it works.** A revalidated page is a cache miss on its next request,
  and a miss renders blocking with a fresh response. So a cached 404 is
  never served stale, and the moment an edition appears is always a correct
  render.
- **The cost.** Each request for a missing edition is one render and one
  API read.
- **The handler.** It takes no input; it can only revalidate paths the
  server itself recorded. It answers 404 to anything that came through nginx
  (X-Real-IP is set). A failed request is logged as
  `[missing-editions] invalidation request failed: ...` in the frontend
  journal.
- **State is per process.** A new release starts with an empty ISR cache.
  After a bare service restart, a 404 cached before the restart is no longer
  tracked. If the edition then appears, that page can show the not-found
  head until its next regeneration. Then the earlier behaviour returns,
  limited to those few pages.

**Fallback template pages (O88).** A live story whose edition has no AI
render yet is shown with the rule-based template: generic lines, no article
body. Such an edition is still served (200, own canonical) but marked
`noindex, follow`, with no hreflang, and never listed in the sitemap.

- The API reports this per edition (`editions.<locale>.indexable` on
  `/posts/{id}`), using the same gate as the sitemap.
- Recovery is automatic: once the AI render is cached, the next page render
  is indexable and the next hourly sitemap build lists the edition.
- Nothing is noindexed by hand, and no decision is stored.

**Referrer-Policy (O87).** nginx is the only source of this header: the
vhost hides any upstream value.

- `/go/*` sends `no-referrer`, chosen by the `map` at the top of
  `server/nginx/cyberalertx.conf`.
- Every other path keeps `strict-origin-when-cross-origin`.
- To install the vhost after a change, run steps 1, 4 and 5 of "One-time:
  enable the extended log" in server/README.md: back up to `/root`, copy
  from the finalized release, `nginx -t`, then reload (restore the backup if
  `nginx -t` fails).

**Measurement.** Campaign tags on new posts, the `/go` follow-click counter and
the daily channel snapshot are described, with privacy and retention, in
[growth/MEASUREMENT.md](../growth/MEASUREMENT.md). Search Console and Bing
setup: [growth/SEARCH_CONSOLES.md](../growth/SEARCH_CONSOLES.md).

