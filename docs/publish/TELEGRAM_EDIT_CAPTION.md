# Correcting a published Telegram post: `edit-caption`

26 Nov 2026. Code: `cyberalertx/publish/edit.py`, command in
`cyberalertx/tools/publish.py`. Tests: `tests/test_telegram_edit_caption.py`.

Re-renders a published Telegram **photo** post's caption from the story's current,
approved edition (the cached render: no AI call), exactly as a send renders it
today, and replaces it with `editMessageCaption`, keeping the inline keyboard
("Read the full analysis"). Nothing is reposted, no job is created.

```bash
# dry run (default): target, eligibility, live and proposed caption, differences, buttons
python -m cyberalertx.tools.publish edit-caption s:<story>:en:telegram:initial

# a post sent before captions were recorded: read the live caption from the public channel page
python -m cyberalertx.tools.publish edit-caption s:<story>:ua:telegram:initial --fetch-live

# apply (needs the bot token, as a send does)
python -m cyberalertx.tools.publish edit-caption s:<story>:en:telegram:initial \
    --apply --reason "CVE links pointed at unpublished NVD records"
```

Exit codes: 0 done or eligible (dry run), 2 refused, 1 rejected by Telegram,
3 uncertain (the answer was lost; re-running is safe: an edit sets the caption,
it never adds a post).

## Refused when

- the job is not a Telegram job, or not `published` (`outcome_unknown` must be
  reconciled first), or is mid-send;
- no numeric message id is recorded (e.g. imported from the legacy ledger);
- the message is not in this integration's publication ledger for that article
  and locale, the ledger names it for more than one channel (ambiguous), or the
  locale's configured channel is no longer the one it was posted to;
- the post was sent as text (only photo captions are edited);
- the current edition is unavailable (not rendered, withheld) or fails a send
  gate (quality, format);
- the caption breaks Telegram's limits (1024 visible characters, tags).

## What `--apply` changes

Only the job record of that publication, in `data/publish_jobs.json`:

- `history`: one event: `edited` (message id, chat, locale, reason, caption
  hash; `result: not modified` when Telegram already showed it),
  `edit_unknown` (uncertain answer) or `edit_failed` (rejected);
- on success, `external_state.caption` / `.buttons` (what is live now) and
  `.caption_edited_at`, and `content_hash` (the edition now shown).

Untouched: status, message id, URLs, media, completion time, attempts; the
publication ledger `data/telegram_published.jsonl` (it records which message was
sent; an edit does not change that) and every other job. Repeating the command
when the live caption already matches sends nothing and records nothing.

Since this version every Telegram send also records the caption and buttons it
was sent with in `external_state`, so later dry runs can show the live caption.

## Rollback

The command adds no schedule or configuration. A wrong edit is corrected the
same way: fix the edition, run `edit-caption` again. To remove the command,
switch to the previous release; the extra `external_state` and history fields
are ignored by older code.
