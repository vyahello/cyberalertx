# CyberAlertX documentation

New here? Read the [project README](../README.md), then
[architecture.md](architecture.md). To run production, keep
[operations/OPERATIONS.md](operations/OPERATIONS.md) open.

Each document is one of three kinds:

- **Current** describes the system as it is and is kept up to date.
- **Reference** is background that changes rarely.
- **Historical** records a finished phase. It keeps its original facts, numbers and
  paths, and a note at the top says so. Do not follow its commands.

## Start here

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | Services, the life of a story, storage, publishing, what happens when a part fails |
| [HISTORY.md](HISTORY.md) | How the project was built and why it looks the way it does |
| [release/OPEN_ISSUES.md](release/OPEN_ISSUES.md) | The issue register (O1 to O110): what is open, what was fixed, with evidence |

## Current

### Running production

| Document | What it covers |
|---|---|
| [operations/OPERATIONS.md](operations/OPERATIONS.md) | Daily checks, releases, rollback, backups, publishing switch, recovery, sitemap |
| [../server/README.md](../server/README.md) | Units, logs, visitor analytics, maintenance commands, troubleshooting |
| [release/O28_RECONCILIATION_RUNBOOK.md](release/O28_RECONCILIATION_RUNBOOK.md) | Copying JSON to PostgreSQL again after an outage |
| [release/ROLLBACK_RUNBOOK.md](release/ROLLBACK_RUNBOOK.md) | Only its §3 (stopping publishing) and §5 (migration 005) are current |
| [admin/ADMIN_DASHBOARD.md](admin/ADMIN_DASHBOARD.md) | The `/admin` control room and operator alerts |

### Publishing

| Document | What it covers |
|---|---|
| [publish/PUBLICATION_ENGINE.md](publish/PUBLICATION_ENGINE.md) | The queue: jobs, states, retries, commands |
| [publish/TELEGRAM_PHOTO_DELIVERY.md](publish/TELEGRAM_PHOTO_DELIVERY.md) | Testing a photo before sending, and uploading it when Telegram cannot fetch it |
| [publish/TELEGRAM_QUEUE_AGEING.md](publish/TELEGRAM_QUEUE_AGEING.md) | How an older top story avoids expiring in the queue |
| [publish/TELEGRAM_EDIT_CAPTION.md](publish/TELEGRAM_EDIT_CAPTION.md) | Correcting a published Telegram post |
| [threads/THREADS_SETUP.md](threads/THREADS_SETUP.md) | Accounts, tokens and publishing rules for Threads |
| [threads/EDITORIAL_STYLE.md](threads/EDITORIAL_STYLE.md) | How Threads posts are written and checked |

### Content

| Document | What it covers |
|---|---|
| [editorial/EDITORIAL_REVIEW_PROCESS.md](editorial/EDITORIAL_REVIEW_PROCESS.md) | Review modes, the evidence gate, the editor's daily routine |
| [editorial/TELEGRAM_FORMAT.md](editorial/TELEGRAM_FORMAT.md) | Structure and accuracy rules of a Telegram post |

### Illustrations

| Document | What it covers |
|---|---|
| [media/VISUAL_SYSTEM_V4.md](media/VISUAL_SYSTEM_V4.md) | The renderer in use: visual brief, scenes, evidence rules |
| [media/LOCALIZED_ILLUSTRATIONS.md](media/LOCALIZED_ILLUSTRATIONS.md) | Separate EN and UA images, and Ukrainian labels |
| [media/V41_MIGRATION.md](media/V41_MIGRATION.md) | Which image an article shows, redrawing older images, going back to V3 |
| [media/MEDIA_ENGINE.md](media/MEDIA_ENGINE.md) | Share cards, asset store, image routes |

### Growth

| Document | What it covers |
|---|---|
| [growth/MEASUREMENT.md](growth/MEASUREMENT.md) | What is measured, how, and for how long it is kept |
| [growth/SEARCH_CONSOLES.md](growth/SEARCH_CONSOLES.md) | Connecting Google Search Console and Bing |
| [growth/CHANNEL_PROFILES.md](growth/CHANNEL_PROFILES.md) | Texts of the Telegram and Threads profiles |

### Code

| Document | What it covers |
|---|---|
| [../frontend/README.md](../frontend/README.md) | The website: structure, data flow, caching, tests |
| [design/DESIGN_SYSTEM.md](design/DESIGN_SYSTEM.md) | Colours, type, components |

## Reference

| Document | What it covers |
|---|---|
| [editorial/ENGLISH_STYLE_GUIDE.md](editorial/ENGLISH_STYLE_GUIDE.md), [editorial/UKRAINIAN_STYLE_GUIDE.md](editorial/UKRAINIAN_STYLE_GUIDE.md) | House style for each language |
| [editorial/UKRAINIAN_CYBERSECURITY_GLOSSARY.md](editorial/UKRAINIAN_CYBERSECURITY_GLOSSARY.md) | Ukrainian security terms |
| [editorial/BENCHMARK_EXAMPLES.md](editorial/BENCHMARK_EXAMPLES.md) | Briefs before and after editing |
| [intel/STORIES_AND_EVIDENCE.md](intel/STORIES_AND_EVIDENCE.md) | Grouping articles into stories, counting sources, relevance |
| [intel/INTELLIGENCE.md](intel/INTELLIGENCE.md) | Importance, confidence, breaking news and the daily selection |
| [media/IMAGE_GENERATION.md](media/IMAGE_GENERATION.md) | Why images are drawn as SVG on this server, storage and delivery |
| [media/V41_QUARANTINE_CANARY.md](media/V41_QUARANTINE_CANARY.md) | Trying a new renderer without publishing its images |

## Historical records

| Document | Record of |
|---|---|
| [growth/GROWTH_BASELINE_2026-12-02.md](growth/GROWTH_BASELINE_2026-12-02.md), [growth/O88_FALLBACK_INVENTORY.md](growth/O88_FALLBACK_INVENTORY.md) | Audience and search baseline, 2 December 2026 |
| [media/V4_ACTIVATION_PLAN.md](media/V4_ACTIVATION_PLAN.md), [media/V41_BACKFILL_PLAN.md](media/V41_BACKFILL_PLAN.md) | Plans for introducing V4 and V4.1, November 2026 |
| [media/VISUAL_REVIEW.md](media/VISUAL_REVIEW.md), [V3](media/VISUAL_REVIEW_V3.md), [V4](media/VISUAL_REVIEW_V4.md), [V4.1](media/VISUAL_REVIEW_V41.md) | Image reviews of each renderer version |
| [release/RELEASE_2026-11-05.md](release/RELEASE_2026-11-05.md) | Release `b509775` (O27 and O28), 5 November 2026 |
| [release/O27_API_READ_PATH_REPORT.md](release/O27_API_READ_PATH_REPORT.md), [release/O28_REVIEW_PERSISTENCE_REPORT.md](release/O28_REVIEW_PERSISTENCE_REPORT.md) | Investigations of O27 and O28 |
| [release/STAGE_C_RUNBOOK.md](release/STAGE_C_RUNBOOK.md), [release/STAGE_C_REPORT.md](release/STAGE_C_REPORT.md), [release/SINGLE_REPOSITORY_CONSOLIDATION_REPORT.md](release/SINGLE_REPOSITORY_CONSOLIDATION_REPORT.md) | Move to immutable releases and one checkout, 4 November 2026 |
| [release/DEPLOYMENT_RUNBOOK.md](release/DEPLOYMENT_RUNBOOK.md), [release/PRODUCTION_READINESS.md](release/PRODUCTION_READINESS.md), [release/SECURITY_REMEDIATION.md](release/SECURITY_REMEDIATION.md) | Release preparation (phase 7) |
| [audit/BASELINE_AUDIT.md](audit/BASELINE_AUDIT.md), [REDESIGN_REPORT.md](REDESIGN_REPORT.md) | Audit and redesign, November 2026 |
| [editorial/CONTENT_AUDIT.md](editorial/CONTENT_AUDIT.md), [editorial/EDITORIAL_QUALITY_UPGRADE_REPORT.md](editorial/EDITORIAL_QUALITY_UPGRADE_REPORT.md) | Editorial quality upgrade |
| [intel/PHASE2_REPORT.md](intel/PHASE2_REPORT.md), [media/PHASE3_REPORT.md](media/PHASE3_REPORT.md), [publish/PHASE4_REPORT.md](publish/PHASE4_REPORT.md), [threads/PHASE5_REPORT.md](threads/PHASE5_REPORT.md), [admin/PHASE6_REPORT.md](admin/PHASE6_REPORT.md) | Phases 2 to 6 |
| [telegram-publisher-discovery.md](telegram-publisher-discovery.md) | Study for the first Telegram publisher, June 2026 |

## Conventions

- **Paths** on the server are written as `$APP_HOME` (checkout, `.env`, data),
  `$APP_ROOT` (releases), `$BACKUPS` and `$OPS_TOOLS` (release tools). Real paths,
  addresses and credentials are never written here: this repository is public.
- **Languages** are `en` and `ua` in code and addresses, and EN and UA in text. The
  HTML language of the Ukrainian edition is `uk`.
- **When something changes,** update the current document in the same commit, and
  add a dated note to a historical one instead of rewriting it.
