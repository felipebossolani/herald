# Privacy and LGPD

This page describes how a Herald deployment handles personal data when the email notifier is
enabled. The operator of a Herald instance is the data controller (*controlador*) under Brazil's
LGPD (Lei nº 13.709/2018); adapt this text to your deployment and publish it at the
`privacy_url` configured for the email notifier.

## What is collected

Only for email subscribers:

| Field | Purpose |
|---|---|
| Email address | Deliver the briefing |
| Language (`pt-BR` / `en`) | Choose the briefing edition |
| `created_at`, `consent_at`, `consent_source` | Record when and where consent was given |
| Token | Confirm and unsubscribe links without exposing the address |
| `unsubscribed_at` | Honor and prove the opt-out |

Herald does not use tracking pixels, click tracking, or third-party analytics. Telegram, Slack,
Discord and webhook deliveries go to channels the operator controls and store no subscriber data.

WhatsApp recipients are phone numbers the operator lists in `config.json`; Herald stores them
nowhere else and masks them in logs and run reports. Messages go through Meta's WhatsApp
Business Cloud API, so Meta processes the number and the message under its own terms. Add a
number only after its owner explicitly agreed to receive the briefing on WhatsApp, and keep a
record of that consent. Replies with `STOP` / `PARAR` are not processed automatically yet: the
operator removes the number from `recipients` when someone opts out.

## Legal basis and opt-in

Consent (LGPD art. 7, I). Subscription is double opt-in:

1. `herald subscribers add someone@example.com --lang pt-BR --source "site form"` stores the
   address as `pending` and sends a confirmation message.
2. The subscriber confirms through the link (operator endpoint that calls
   `herald subscribers confirm <token>`) or by replying, in which case the operator runs the same
   command.
3. Only `active` subscribers receive briefings.

When consent was already collected and confirmed elsewhere (for example, an existing double
opt-in list), import with `--confirmed --source "<where>"` so the record shows its origin.

## Unsubscribe

Every email has an unsubscribe link and `List-Unsubscribe` headers (one-click when an HTTP
endpoint is configured in `unsubscribe_base_url`, `mailto:` otherwise). Opt-outs take effect
before the next delivery: `herald subscribers unsubscribe <email-or-token>`.

## Data subject rights (LGPD art. 18)

| Right | Command |
|---|---|
| Access / portability | `herald subscribers export <email>` (JSON) |
| Correction | re-run `add` with the new language |
| Deletion | `herald subscribers delete <email>` |
| Revoke consent | `herald subscribers unsubscribe <email>` |

## Retention

| Record | Kept for |
|---|---|
| Pending (unconfirmed) sign-ups | 7 days, then deleted |
| Unsubscribed records | 30 days (proof of opt-out), then deleted |
| Active subscribers | while subscribed |
| Published stories (no personal data) | `history.retention_days` (default 365) |

Pruning runs automatically at the end of every pipeline run, or manually with
`herald subscribers prune`.

## Storage and sharing

Subscriber data lives in its own SQLite file, `<data_dir>/subscribers.db`, separate from the
story history (`herald.db`), so it can be excluded from caches and shared backups. The bundled
GitHub Actions workflow does not cache it; run the email notifier from a host you control. It is
shared only with the SMTP provider configured by the operator, for delivery. Keep the file private
and back it up encrypted.
