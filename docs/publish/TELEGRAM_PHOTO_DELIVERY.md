# Telegram photo delivery: preflight, upload fallback, diagnostics

26 Nov 2026. Code: `cyberalertx/publish/photo_check.py`,
`cyberalertx/publish/destinations.py` (`TelegramDestination`),
`cyberalertx/publish/telegram.py` (`send_photo_file`),
`cyberalertx/tools/media_fetches.py`. Tests: `tests/test_telegram_photo_preflight.py`,
`tests/test_media_fetches.py`.

## Request path of a Telegram photo

1. The publisher sends `sendPhoto` with the story's image URL,
   `https://cyberalertx.com/media/<asset>/telegram.png` (the canonical
   illustration's 1200x675 derivative, from the API payload on every attempt).
2. Telegram's servers fetch that URL. They reach Cloudflare at their nearest
   edge (Amsterdam, ray suffix `-AMS`, from 149.154.160.0/20).
3. On a cache miss Cloudflare asks the origin: nginx (vhost `cyberalertx`)
   proxies `/media/` with every other non-API path to the Next.js server
   (`location /`, port 3000). nginx serves no file itself.
4. The Next.js route `app/media/[asset]/[file]/route.ts` reads the validated
   asset from the API (`/media/{asset_id}`, localhost only) and renders the
   variant with sharp on each request; `Cache-Control: public, max-age=86400,
   s-maxage=86400`, so Cloudflare keeps it for a day per edge.

nginx writes one JSON line per request to `/var/log/nginx/cyberalertx-access.jsonl`
(rotated daily, 365 days, `create 0640 www-data adm`): time, path, status,
bytes, request and upstream time, client IP, Cloudflare ray (`ray`, with the
edge's airport code) and user agent. Errors: `/var/log/nginx/error.log` (shared).

## The 25 Nov failures

Inception's photo was refused three times (06:17, 08:16, 11:50 EET) with
`Bad Request: failed to get HTTP URL content`. The access log has **no request
for it from Telegram** at any of those times, while the same image was served
to Meta, crawlers and browsers (200, 774,627 bytes) throughout the day.
Successful sends always show Telegram's own fetch a second or two after the
send (`TelegramBot (like TwitterBot)`, 149.154.161.x, `-AMS`). So the failing
fetches never reached the origin: they ended at Cloudflare's edge or on
Telegram's side. Cloudflare's own logs (not available on this plan) or its
dashboard's Security > Events, shortly after an incident, are the only places
that can say which. `python -m cyberalertx.tools.media_fetches --job <id>` lists
the evidence for any job.

The publisher's own requests reach Cloudflare at another edge (Paris, `-CDG`),
so a fetch from this server warms that edge, not necessarily Telegram's.

## What the publisher does now

Before every photo send (`CYBERALERTX_TELEGRAM_PHOTO_PREFLIGHT`, default on):

1. **Preflight.** GET the exact public URL through the same path (Cloudflare,
   nginx, Next.js); connect 5 s, total 20 s; no redirects, cookies or
   credentials; user agent `cyberalertx-telegram-preflight/1.0`. Checks:
   status 200; content type PNG, JPEG or WebP; body non-empty and as long as
   declared; signature matches the type; structure complete (PNG IHDR and IEND,
   JPEG end marker, WebP RIFF length); Telegram's limits (width + height <=
   10000, aspect ratio <= 20, at most 10 MB).
2. **Failure, nothing sent.** The job waits (no attempt spent):
   - `temporary` (network error, timeout, 5xx, 429, truncated body): next try in 20 min;
   - `permanent` (404, 403, other 4xx, redirect, not an image, corrupt, too
     large): next try in 1 h, and `OPERATOR ACTION NEEDED` in the journal; it
     will not heal while the CDN caches that answer for the URL. The job keeps
     waiting until the image is fixed or redrawn (a new asset id, a new URL) or
     its 48 h window closes.
   Without a required illustration (`CYBERALERTX_TELEGRAM_REQUIRE_ILLUSTRATION=0`)
   the text post is sent instead, as for a refused photo.
3. **Send by URL.** On success Telegram's answer is logged with the message id.
4. **Upload fallback** (`CYBERALERTX_TELEGRAM_PHOTO_UPLOAD_FALLBACK`, default on).
   If Telegram answers that it could not fetch or use the photo
   (`missing_media`: "failed to get HTTP URL content", "wrong file identifier"
   ...), the verified bytes are uploaded with `sendPhoto` multipart in the same
   attempt. A refused photo posted nothing, so this cannot duplicate a post. It
   is never done after an uncertain answer (500, timeout after sending:
   `outcome_unknown`, reconciled as before) or a temporary one (502/503/504,
   retried as before). An image over Telegram's 5 MB URL limit is uploaded
   directly.
5. If the upload is refused too, the existing rule applies: `photo refused`,
   a temporary failure that spends the attempt; the post is never sent without
   its image.

Unchanged: the ledger check before any send (no duplicate initial post), job
ids, history, retry and backoff policy, and the text fallback rules.

## Logs

One JSON line per step, logger `cyberalertx.publish.destinations`, message
`telegram photo {...}`:

- `stage: preflight`: `job_id`, `story`, `locale`, `asset`, `path` (never a
  query string), `status`, `content_type`, `bytes`, `ms`, `format`, `width`,
  `height`, `cache` (cf-cache-status), `age`, `cf_ray`, `result`, `reason`;
- `stage: sent`: `transport` (`url` or `upload`), `message_id`;
- `stage: refused`: `transport`, `error_category`, `error` (Telegram's description).

The bot token is never logged (it is part of the Bot API URL, which is not
logged; the preflight never talks to Telegram).

```bash
journalctl -u cyberalertx-telegram --since today -o cat | grep 'telegram photo'
python -m cyberalertx.tools.media_fetches --job s:<story>:<en|ua>:telegram:initial
python -m cyberalertx.tools.media_fetches --asset <16-hex asset id>
```

The preflight's `cf_ray` appears as `ray` in the access log for the same request.
Telegram's own fetch is the next `TelegramBot` line for that path.

## Log access for the application user

The tool and the investigation above need read access to
`/var/log/nginx/cyberalertx-access.jsonl*` only. Today the `cax` user can read
it through the `adm` group (files are `0640 www-data adm`, recreated so on every
rotation), so **nothing has to change to use it**.

`adm` is broader than needed: it also reads `auth.log`, `syslog` and the
systemd journal (ACL on `/var/log/journal`). If the server admin wants least
privilege, the procedure below gives a dedicated group read access to this one
log and survives rotation. It is optional and not applied by the code.

```bash
# 1. A group that may read only the cyberalertx access log
sudo groupadd --system cyberalertx-logs
sudo usermod -aG cyberalertx-logs cax

# 2. The current and rotated files
sudo chgrp cyberalertx-logs /var/log/nginx/cyberalertx-access.jsonl*

# 3. Rotation keeps it: in /etc/logrotate.d/cyberalertx-access change
#      create 0640 www-data adm
#    to
#      create 0640 www-data cyberalertx-logs
sudo logrotate -d /etc/logrotate.d/cyberalertx-access      # dry run: no errors

# 4. Check (after a new login, so the group applies)
sudo -u cax head -c 200 /var/log/nginx/cyberalertx-access.jsonl
```

Only then, if wanted, remove the broad grant: `sudo gpasswd -d cax adm`. That
also removes `cax`'s read access to the system journal; keep journal access
(needed for `journalctl -u cyberalertx-*`) with
`sudo usermod -aG systemd-journal cax`. nginx keeps writing the file as
`www-data`; nothing in nginx or the services changes. To undo: reverse step 3,
`sudo chgrp adm /var/log/nginx/cyberalertx-access.jsonl*`, and `sudo usermod -aG adm cax`.
