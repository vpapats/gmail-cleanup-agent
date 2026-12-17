# Gmail Cleanup Agent (Safe Triage)

A conservative, production-oriented Gmail triage system for personal inbox cleanup.

## Settings dashboard

The [read-only GMAIL FOMO dashboard](https://vpapats.github.io/gmail-cleanup-agent/) shows the active settings, API access, technical decision rules, schedules, and links to run evidence. GitHub Pages rebuilds it from the repository files after each push to `main`. It shows credential names only; secret values and Gmail content are not published.

The files under `config/`, `src/`, and `.github/workflows/` remain the source of truth. The dashboard links to each source and displays the commit from which it was built.

## Weekly quality auditor

Public Actions artifacts contain allowlisted numeric counters and authenticated Fernet ciphertext bound to the run ID. Raw CSV and JSONL stay on the ephemeral runner. The weekly auditor needs the same GMAIL_FOMO_STATE_KEY as triage. Keep this key available through the audit retention period. The manual Protect legacy audits workflow creates a verified encrypted JSONL backup with a 30-day lifetime and never deletes originals.

The repository includes a read-only weekly auditor. Every Monday at 09:00 `Europe/Athens` it downloads the audit artifacts from all successful scheduled Gmail Triage runs in the previous calendar week, independently re-evaluates every unique labeling decision with `google/gemini-3.1-flash-lite`, and sends exactly one concise Greek conclusions email.

The weekly job never creates, removes, or changes Gmail labels and does not alter workflow configuration at runtime. Its only Gmail write is the conclusions email. If artifacts or message content are unavailable, the email reports the missing evidence instead of inventing results. A deterministic email ID prevents duplicate sends on reruns.

Manual run: GitHub Actions → `Gmail Weekly Quality Audit` → `Run workflow`.

## What it does

- Connects to Gmail using OAuth2 with refreshable tokens.
- Classifies messages as `kept`, `action_needed`, or `digest_and_trash`.
- Starts by treating attachments, replies, and finance/legal/work signals as important; the model may revise these caution signals.
- Protects starred Gmail messages from summary trashing.
- Generates a one-line summary before any destructive action.
- Sends a daily `Today's GMAIL FOMO summary` email for reviewed/noisy messages, including each message's Gmail receipt date in Athens time.
- Supports **shadow mode** (no deletion) and **active mode** (trash enabled).
- Logs every decision/action to persistent JSONL + CSV audit files.
- Applies status labels in Gmail:
  - `AI/Kept`
  - `AI/Action-Needed`
  - `AI/Digest-and-Trash`
- Sends summarized `digest_and_trash` messages to Trash only after the digest email is sent.
- Marks summarized messages with `AI/FOMO-Summarized`.
- Restores false positives marked with `AI/Wrongly-Trashed`, explains them in the next daily summary, and learns content-level signals without protecting the sender universally.

## Project structure

```
.
├── src/
│   ├── auth.py
│   ├── gmail_client.py
│   ├── classifier.py
│   ├── triage.py
│   ├── audit.py
│   └── models.py
├── scripts/
│   ├── setup_labels.py
│   ├── run_triage.py
│   ├── validate.py
│   └── gmail_oauth_bootstrap.py
├── config/
│   └── settings.example.yaml
├── dashboard/
│   └── index.html
├── docs/
│   ├── gmail-oauth-setup.md
│   └── daily-reliability.md
└── README.md
```

## Setup

1. Create Google OAuth Desktop credentials and enable Gmail API.
2. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

3. Bootstrap token:

```bash
python scripts/gmail_oauth_bootstrap.py --client-json /path/to/client_secret.json
```

4. Export secrets (or load from a secret manager):

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REFRESH_TOKEN`
- `OPENROUTER_API_KEY` for model-based sorting through OpenRouter.
- The automation is pinned to `google/gemini-3.1-flash-lite`.

The Gmail OAuth token must include `gmail.modify`, `gmail.labels`, and `gmail.send`.
Regenerate `GOOGLE_REFRESH_TOKEN` after adding the daily summary email feature.

5. Create runtime config:

```bash
cp config/settings.example.yaml config/settings.yaml
```

Keep `mode: shadow` for initial rollout.

## Safe initial configuration

- Use narrow `approved_trash_senders` (newsletter/no-reply only).
- Use `candidate_queries` that exclude existing `AI/*` labels so already-checked mail is not reviewed again.
- Keep `max_messages_per_run: 50` so the daily summary stays readable.
- Keep `recent_messages_per_run: 50` so the newest inbox mail is prioritized within the 50-message daily limit.
- Keep `candidate_scan_limit: null` to paginate the complete unreviewed inbox history without reviewing more than 50 emails per run.
- Keep `use_model: true` to let Gemini scan email text and supported attachments.
- Keep `mode: shadow` until you have reviewed several audit runs.
- Keep `min_trash_confidence` high enough to block uncertain classifications. The active configuration uses `0.85`; starred and feedback-protected messages remain hard-blocked from Trash.

## Validation flow

1. Ensure labels:

```bash
python scripts/setup_labels.py --config config/settings.yaml
```

2. Run shadow triage:

```bash
python scripts/run_triage.py --config config/settings.yaml --audit-dir audit
```

3. Review potential trash candidates:

```bash
python scripts/validate.py --audit-csv audit/audit.csv
```

4. Inspect Gmail labels (`AI/Kept`, `AI/Action-Needed`, and `AI/Digest-and-Trash`).

## Daily GMAIL FOMO summary

The scheduled GitHub Actions workflow targets 09:17 `Europe/Athens` throughout the year,
with a 10:17 fallback. Explicit UTC cron candidates avoid dependence on timezone-aware
scheduler registration; an Athens-aware gate selects the two valid slots across daylight
saving changes. Before scheduled or recovery execution continues, the gate checks every
same-day workflow run. If any earlier `Run triage` step started, the later run skips triage
to avoid duplicate email or Gmail actions. If the earlier run never reached triage, the
fallback or independent recovery may run. GitHub Actions can still start a scheduled run
late, and the summary email is sent after setup, Gmail checks, and AI review complete, so the
delivery time can vary.

GMAIL FOMO gradually works through inbox backlog by selecting inbox messages that do not
already have one of its AI labels. Candidate discovery paginates through every matching
message ID, always keeps a slice of the newest inbox mail in the run, then fills the remaining
quota from the oldest unreviewed messages. The production query has no receipt-date cutoff,
so this backlog includes the full available mailbox history, including emails from the
account's earliest years. It still reviews at most 50 emails in a run, and every referenced
email in the daily summary includes its Gmail `Received:` date.

The daily summary also checks emails received on the same month/day in prior years. It
searches Gmail receipt timestamps in `Europe/Athens` from 1970 onward, skips invalid dates in
non-leap years, and lists every matching message with its subject, sender, receipt date and
its own Gmail link. Metadata is retrieved in batches of up to 50 messages; each message still
counts as an API request. Every match is re-reviewed with the current classifier and stored user-feedback examples;
the report lists proposed category-label changes, unchanged decisions, and low-confidence
deferrals, and includes a fresh one-sentence content digest plus the re-evaluated label result
for every reviewed message. At most 10 historical messages have their contents fetched and are
classified per run; remaining
IDs are kept in the encrypted `gmail-fomo-state` queue and resumed on later runs. A transient
historical review error keeps the batch queued and suppresses the result-bearing summary until
the retry succeeds; a Gmail-confirmed deleted message is reported as unavailable and evicted
from the queue, while an unconfirmed lookup failure remains queued. After the report is sent,
confident label changes may replace an older AI
category. Historical review never moves these emails to Trash. If a historical email is classified as
digest-and-trash, it also receives the existing `AI/FOMO-Summarized` marker so it cannot enter a
later pending-trash queue. The workflow verifies the target Athens date, receipt dates, and
that every newly discovered match is either reviewed or in the resumable queue. The lookup includes previously
FOMO-labeled mail, while excluding sent messages, drafts, spam, trash, and FOMO's own reports
and correction-state messages.
Each daily digest and historical review entry also includes a direct Gmail thread link, so
reviewed messages can be opened from the report without searching the mailbox manually.

When `daily_summary.enabled` is true:

- `digest_and_trash` emails are summarized with the selected OpenRouter model.
- The digest is sent to the authenticated Gmail account.
- Each reviewed email is marked with `AI/FOMO-Summarized`.
- In `active` mode, summarized emails are moved to Trash only after the digest email sends successfully.

## Activate real trashing

1. Confirm no false positives across multiple shadow runs.
2. Keep sender list narrow.
3. Set `mode: active` in `config/settings.yaml`.
4. Re-run triage and monitor `audit/audit.csv` and Gmail Trash.

## Correct a wrongly trashed message

1. In Gmail, apply the label `AI/Wrongly-Trashed` to the message.
2. The next daily automation run immediately restores it to the inbox and independently reviews the content and supported attachments.
3. The correction reason, evidence, certainty, and reusable lesson are included in the normal `Today's GMAIL FOMO summary` email; no separate correction email is sent.
4. After that summary is successfully sent and the correction ID is safely committed to the encrypted GitHub state, the automation removes trash-related AI labels and `AI/Wrongly-Trashed`, leaving `AI/Kept`. If delivery or state verification fails, the restored email remains pending so the next daily run retries it.

`AI/Wrongly-Trashed` is a pending feedback control, not a fifth category. `AI/Kept` is the
only correction label left after successful review. Completed correction IDs are stored in
`.gmail-fomo/feedback-state.enc.json` on the dedicated `gmail-fomo-state` branch. The
repository is public, so the file contains only an authenticated Fernet ciphertext; the
dedicated `GMAIL_FOMO_STATE_KEY` Actions secret is never committed. Every update uses the
previous GitHub blob SHA, then downloads, decrypts, and verifies the remote state before any
pending correction label is removed. Future messages are matched to at most three prior
corrections using meaningful
signals such as warranty records, attachments, order references, reply context, financial
records, or deadlines. A sender/domain match alone is deliberately insufficient and never
creates blanket sender protection.

The one-time `Migrate Gmail Feedback State` workflow copies IDs from the former unsent Gmail
draft into the encrypted branch state. It deletes the legacy draft only after remote
read-back verification and never sends a summary or other email.

Product-specific warranty information and warranty documents are hard-kept even when the
surrounding email appears promotional. Warranty expiration is not evaluated. Promotions that
only offer a new or extended warranty remain eligible for normal promotional classification.

## Automation (GitHub Actions)

This repository includes `.github/workflows/gmail-triage.yml` to run triage automatically
at 09:17 `Europe/Athens`, with a duplicate-safe fallback at 10:17. A deduplicated
`daily_recovery` dispatch is reserved for an independent watchdog when GitHub does not create
either scheduled event.

`.github/workflows/gmail-triage-watchdog.yml` is that watchdog. It runs separately on
GitHub-hosted runners at 10:35, 14:35, and 18:35 `Europe/Athens`, so it does not depend on
Codex, an open app, or a local computer. It checks the actual `Run triage.started_at` value
twice before any recovery dispatch, waits for the covered or recovered run, and verifies its
checked-out SHA, successful triage step, completion counters, and non-empty audit artifact.
It then reads back the exact daily Gmail summary, requires the `SENT` label, and requires a
valid `Received:` date for every referenced email. The staggered slots reduce missed-event
risk, but GitHub scheduled workflows remain best-effort; a GitHub-wide scheduler outage can
still prevent both the primary workflow and its watchdog schedules. GitHub may also disable
scheduled workflows in a public repository after 60 days without repository activity.

You can also trigger it manually with **Run workflow** in GitHub Actions.
This is the production scheduler path (GitHub-hosted runners), not a Colab scheduler.

Required repository secrets:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REFRESH_TOKEN`
- `GMAIL_FOMO_STATE_KEY` (a dedicated Fernet key; never reuse a Google or OpenRouter secret)
- `OPENROUTER_API_KEY_AETHERISPC` for model-based sorting through OpenRouter (mapped to `OPENROUTER_API_KEY` in the workflow).
- Model: `google/gemini-3.1-flash-lite`.
- Optional variable: `OPENROUTER_MAX_ATTACHMENT_BYTES` defaults to `750000`.

The workflow runs:

```bash
PYTHONPATH=. python scripts/run_triage.py --config config/settings.yaml --audit-dir audit
```

If a workflow run fails quickly with exit code 1, check the **Validate required secrets**
step in the run logs/summary and ensure these GitHub repository secrets are set:
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN`.

If the **Validate Gmail auth** step reports `invalid_grant`, Google rejected the stored
refresh token. Regenerate it with `scripts/gmail_oauth_bootstrap.py`, then replace the
`GOOGLE_REFRESH_TOKEN` repository secret. Scheduled runs skip triage while auth is
invalid so GitHub does not send repeated failure emails; manual runs still fail loudly.

## Notes on safety

- Low-confidence `digest_and_trash` decisions are deferred.
- The model cannot trash starred messages or product-specific warranty records.
- Only `digest_and_trash` messages at or above the configured confidence threshold can be trashed in active mode.
- Starred Gmail messages are always protected and labeled `AI/Kept` instead of being trashed.
- User feedback keeps the corrected email and supplies content-level examples; it does not protect every future email from the sender.
