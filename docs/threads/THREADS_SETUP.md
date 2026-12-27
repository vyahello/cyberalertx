# Threads: two accounts, one Meta app

> **Status (27 Dec 2026): live.** Both accounts have published on schedule since
> 19 November 2026 (`THREADS_ENABLED=1`, up to 3 posts per account in 24 hours). The
> setup and activation steps below are kept for replacing a token or starting on a new
> server.

CyberAlertX publishes to two Threads accounts through **one** Meta app,
"CyberAlertX Publisher" (its Threads App ID is set as `THREADS_APP_ID`):

| Account | Language | Site | Content |
|---|---|---|---|
| `@cyberalertx` | English | https://cyberalertx.com/en | EN editions only |
| `@cyberalertx_ua` | Ukrainian | https://cyberalertx.com/ua | UA editions only |

Each account authorizes the app and gets its own **user access token**
(Meta's User Token Generator) with `threads_basic` and
`threads_content_publish`. The app stays in Development Mode: both
accounts are Threads Testers. App Review is only needed for accounts
beyond the testers.

## Configuration (.env)

```env
THREADS_ENABLED=0                 # the switch: 1 in production; 0 = Threads off, Telegram and the site unaffected
THREADS_APP_ID=                   # one shared app id (not a secret, not a user id)
THREADS_EN_USERNAME=cyberalertx
THREADS_EN_ACCESS_TOKEN=          # written by `setup`, never by hand
THREADS_UA_USERNAME=cyberalertx_ua
THREADS_UA_ACCESS_TOKEN=          # written by `setup`, never by hand
# THREADS_APP_SECRET=             # only if a short-lived token had to be exchanged
# THREADS_DAILY_LIMIT=3           # posts per account per 24 h (pilot)
```

There is no per-account App ID, no per-account secret and no configured
user id. Each account's Threads user id is read from
`GET /v1.0/me?fields=id,username` with **its own token**. It is stored,
with the username, token expiry, scopes and health, in the account
registry `data/threads_accounts.json` (mode 600, no token, no secret).

## Setup (once, and whenever a token is replaced)

As the application user, from the active release:

```bash
cd $APP_ROOT/current && venv/bin/python -m cyberalertx.tools.threads setup
```

1. It asks for the EN and UA tokens with **hidden input**. Pressing Enter
   keeps the current token. Tokens are never command-line arguments.
2. For each token, independently:
   - `/me` must return exactly the expected username;
   - `debug_token` (authenticated by the tester's own token) must report a
     valid token, the same user id, both permissions and the expiry;
   - the two accounts must be different Threads users.
3. A short-lived token is exchanged for a long-lived one (`th_exchange_token`).
   Only then does it ask once for the shared App Secret.
4. Only if **both** accounts pass:
   - the current .env is copied to `~/backups/threads/` (directory 0700,
     file 0600);
   - the THREADS_* lines are rewritten atomically, keeping every other line;
   - both accounts are registered.

   If either account fails, nothing changes.
5. An account already registered to another Threads user is refused unless
   `--allow-identity-change` is given. Identities are never swapped silently.
6. Setup never sets `THREADS_ENABLED=1`.

Check with `venv/bin/python -m cyberalertx.tools.threads status --live`. It
shows the app id, both accounts (username, user id, expiry, scopes, last
verification and publication, queue counts, last error) and the switch.
It never shows a token or the secret.

## Token lifecycle

Token maintenance runs **independently of publishing**: the timer
`cyberalertx-threads-tokens.timer` runs daily at 04:40 (±15 min, catches up
after downtime) and starts `tools.threads maintain` as `cax` from the
active release, with the persistent .env. It runs whether `THREADS_ENABLED`
is 0 or 1. It verifies both accounts and refreshes due tokens. It never
creates a media container or publishing job, never calls `threads_publish`,
never changes `THREADS_ENABLED`, and does not touch Telegram.

A file lock (`data/threads_maintenance.lock`) lets only one refresh run at a
time; the publishing cycle takes the same lock. Install, revert or check
it with the installed, root-owned tools (OPERATIONS.md, "Privileged release
tools"; install them at the active release's commit first):

```bash
sudo bash $OPS_TOOLS/threads_tokens_timer.sh install    # or: uninstall | check
```

Long-lived tokens last 60 days. The actual expiry comes from `debug_token`
and is never assumed. Before every sending run each account is checked
(`/me`: same user id and username). A token with less than 30 days left
that is at least 24 h old is refreshed (`th_refresh_token`):
- the new token is validated first;
- it is then written into .env atomically, with the previous file backed
  up until the write is confirmed;
- the process uses it immediately.

A refusal is logged as `OPERATOR ACTION NEEDED`. An expired, refused or
mis-mapped token stops **only its own account** (`needs_reconnect`). The
other account keeps publishing. Fix: generate a new token and run `setup`.

**Permissions.** Publishing needs only `threads_basic` and
`threads_content_publish`. The current tokens (generated 6 Nov 2026) also
carry `threads_manage_replies`, `threads_manage_insights` and
`threads_read_replies`. Nothing uses them; they are left unchanged for now.
A future token rotation can drop them.

## Publishing

The Telegram timer's run (`tools.publish cycle --send`) also serves
Threads when `THREADS_ENABLED=1`, as destinations `threads@en` and
`threads@ua`. Its rules:
- **Language:** EN editions go to `@cyberalertx`, UA editions to
  `@cyberalertx_ua`. A story without that language is skipped for that
  account, and nothing is translated for Threads.
- **No backlog:** on the first sending run with Threads on, each account
  records `publishing_since`. Older articles are never posted, and Telegram
  history is not imported.
- **One post per event:** articles about one event from different outlets
  can belong to different stories. Each Threads job carries an event
  signature (`threads/events.py`), and an account gets one initial post per
  event: the first report. The signature covers CVEs, named products and
  organisations, the kind of event and what the article itself reports.
  A later article is posted only for a substantive development: exploitation
  confirmed, a breach confirmed after a claim, a patch released, a
  law-enforcement action, or materially more people affected. A new headline
  or a new outlet alone is not one. Planning records the skip as
  `same event as <job>`, and the claim step re-checks under the job-store lock
  (concurrent planners, sends with an unknown outcome). Sponsored pieces,
  webinars, vendor checklists and weekly roundups are never Threads posts.
- **Pilot pace:** at most 1 post per account per run and
  `THREADS_DAILY_LIMIT` (default 3) per 24 h.
- **Image:** the story's canonical illustration, the same asset as the
  website and Telegram (`/media/{asset}/telegram.png`, 1200×675 PNG), with
  its own alt text in the post's language. Without it, or if Threads cannot
  fetch it, the post waits; it is never sent text-only or with another
  picture.
- **Text** (`threads/editorial.py`, rules in
  [EDITORIAL_STYLE.md](EDITORIAL_STYLE.md)): one evidence-checked draft per
  story, written in both languages at once from the source article: a hook
  that is not the headline, what happened, why it matters, advice only when
  the source gives it, then `Reporting: <outlet>` / `Джерело: <outlet>` and
  the article link. Target 350–450 characters, hard limit 500, never
  truncated. The draft is stored (`data/threads_editorial.json`) and reused
  while the evidence is unchanged, so a retry always sends the same text.
  A draft that fails a hard gate is **never published**: the job fails as
  invalid content and there is no fallback to another text. If the writer
  (the site's LLM provider: in production the Claude CLI, with model and effort
  pinned since O107 and O108) is unavailable — the CLI is missing or cannot
  start, it times out or is killed, it cannot connect, or the service
  reports a usage or rate limit, an overload or a 5xx — the job **waits**
  without spending an attempt and is tried again after 30 minutes (next
  publish run), until the article leaves the 48 h publication window, when
  it expires. Authentication or configuration errors ("Not logged in",
  401/403) and malformed answers are not unavailability: they spend attempts
  and the job fails after five, so an operator sees them (O66).
  Discussion prompts are drafted for the editor and never posted; nothing
  replies or comments automatically.

Two-step publication, with the container id saved before every step:

```
create IMAGE container ─▶ FINISHED ─▶ threads_publish ─▶ published (post id, permalink)
   ERROR / image refused → retried later with the image (never text)
   publish timeout / 5xx → container checked: PUBLISHED → the post is found, not re-sent;
                           FINISHED → the same container is retried
```

The job id `{story}:{locale}:threads@{slot}` is the uniqueness key, one per
story per account. The job store records:
- the account and its user id;
- the container and post ids, and the permalink;
- the time, the status and redacted errors.

Restarts resume the saved container, and an unclear outcome becomes
`outcome_unknown` instead of a second post.

## Test posts and activation

Done for both accounts in November 2026. Follow this section only for a new account or
server, starting with `THREADS_ENABLED=0`:

```bash
venv/bin/python -m cyberalertx.tools.publish cycle            # preview: no --send, nothing posted
venv/bin/python -m cyberalertx.tools.threads test-post en --asset <16-hex asset id> --alt "<alt>" --confirm
venv/bin/python -m cyberalertx.tools.threads test-post ua --asset <16-hex asset id> --alt "<alt>" --confirm
```

Each `test-post` publishes **one** post that says it is a test, with a
canonical illustration, and prints the permalink.

To test with genuine content instead, `--story <story key or article
fingerprint>` posts that story exactly as scheduled publishing would. That
means the Threads formatter's text, the story's own canonical illustration
(Threads variant) and its alt text. `--preview` prints the post and checks
that the image serves publicly, and publishes nothing:

```bash
venv/bin/python -m cyberalertx.tools.threads test-post en --story <story> --preview
venv/bin/python -m cyberalertx.tools.threads test-post en --story <story> --confirm
```

A story posted this way predates the account's `publishing_since` (fixed on
the first enabled run), so scheduled publishing can never post it a second
time. The post counts towards the account's daily limit. After both are checked
on Threads, activate scheduled publishing.

Review the writer before activation, without publishing or queueing anything
(the review directory has its own draft cache; the production cache is
never touched):

```bash
venv/bin/python -m cyberalertx.tools.threads editorial-review --out $REVIEW_DIR/threads <story> [<story> ...]
```

### Activation (the only .env edit)

```bash
install -d -m 700 $BACKUPS/threads-activation-$(date +%Y%m%d-%H%M%S)   # call it $B
cp -p $APP_HOME/.env $B/env.before && sha256sum $APP_HOME/.env > $B/env.before.sha256
sed -i 's/^THREADS_ENABLED=0$/THREADS_ENABLED=1/' $APP_HOME/.env
diff $B/env.before $APP_HOME/.env      # exactly one line: THREADS_ENABLED
```

Nothing else changes: not the timer, not the tokens, not Telegram. The unit
reads `.env` at each start, so the next scheduled run picks it up. That run
fixes `publishing_since` and posts nothing older; the first post follows on
a later run. Check `tools.threads status --live`, the job store and the two
profiles after each of the first runs; an unclear outcome is reconciled
(`tools.threads reconcile`), never retried by hand.

Emergency stop: `THREADS_ENABLED=0` (or restore `$B/env.before`). Telegram
and the website are unaffected either way.
