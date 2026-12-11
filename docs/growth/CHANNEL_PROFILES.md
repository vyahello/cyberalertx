# Channel profiles: bios, descriptions and pinned posts

The text of our own Telegram and Threads profiles, kept here so that it stays
in step with the product. An administrator applies it by hand in each app;
nothing in the code posts or edits a profile.

**Why (11 Dec 2026).** Threads shows our posts to people who do not follow us
(84–752 views a day on `@cyberalertx_ua`, 20–220 on `@cyberalertx`), but
followers stayed at 0 and 4. Telegram only reaches its members (9 EN, 4 UA)
and has no discovery. So the profiles do the converting: a reader who likes a
post opens the profile, sees what the account is, and gets one link to the
other channel. Per-post cross-links were rejected: only about 30% of stories
go to both channels, either channel can post first, and the link would repeat
the same story ([MEASUREMENT.md](MEASUREMENT.md) has the counters).

Every link goes through the site's counted redirect with `from=profile`, so
`/go/telegram … from=profile` can only be a click from a Threads bio or pinned
post, and `/go/threads … from=profile` only one from a Telegram description.

Limits: Threads bio 150 characters, Telegram channel description 255,
Threads post 500. Every text below fits.

## Threads `@cyberalertx` (EN)

**Bio**

```
Cyber threats that matter, in plain words: what happened, who is affected, what is confirmed. Every post links to its source.
```

**Link:** `https://cyberalertx.com/go/telegram?ed=en&from=profile`

**Pinned post**

```
What this account is: CyberAlertX, a daily brief on cyber threats.

We follow specialist security media and official advisories, group reports about the same event, and post the ones that matter: what happened, who is affected, and what is confirmed versus only claimed. Every post links to its source.

Follow for the important ones. More alerts on Telegram: https://cyberalertx.com/go/telegram?ed=en&from=profile
Ukrainian edition: @cyberalertx_ua
```

## Threads `@cyberalertx_ua` (UA)

**Bio**

```
Кіберзагрози, які справді важливі, простими словами: що сталося, кого це стосується, що підтверджено. Кожен допис — з посиланням на джерело.
```

**Link:** `https://cyberalertx.com/go/telegram?ed=ua&from=profile`

**Pinned post**

```
Що таке CyberAlertX: щоденний огляд кіберзагроз українською.

Ми відстежуємо профільні медіа й офіційні повідомлення з кібербезпеки, зіставляємо публікації про одну подію й пишемо про головне: що сталося, кого це стосується, що підтверджено, а що лише заявлено. Кожен допис — з посиланням на джерело.

Підписуйтеся, щоб не пропустити важливе. Більше сповіщень — у Telegram: https://cyberalertx.com/go/telegram?ed=ua&from=profile
Англійська редакція: @cyberalertx
```

## Telegram `@cyberalertx_en` (EN): channel description

```
Cyber threats that matter, in plain words: what happened, who is affected, what is confirmed. Every post links to its source.
Also on Threads: https://cyberalertx.com/go/threads?ed=en&from=profile
Site: https://cyberalertx.com/en
```

## Telegram `@cyberalertx_ua` (UA): channel description

```
Кіберзагрози, які справді важливі, простими словами: що сталося, кого це стосується, що підтверджено. Кожен допис — з посиланням на джерело.
Ми також у Threads: https://cyberalertx.com/go/threads?ed=ua&from=profile
Сайт: https://cyberalertx.com/ua
```

## Checking the effect

- Followers and members: the daily channel snapshot
  ([MEASUREMENT.md §3](MEASUREMENT.md)).
- Clicks from the profiles: the `profile` rows of the follow-click summary
  ([MEASUREMENT.md §2](MEASUREMENT.md)).
- Compare the two weeks after the profiles change with the two weeks before.
