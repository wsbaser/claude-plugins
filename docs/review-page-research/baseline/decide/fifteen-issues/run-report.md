# Baseline run report — wsbaser:decide, fifteen-issues

Run date: 2026-11-30. Skill followed exactly as installed. Record validated at `--stage decided` (exit 0, no output).

## Per-issue decisions

| Issue | Title (short) | Decision | By | needsOwner |
|---|---|---|---|---|
| 1 | Broad `except Exception` | `narrow-catch` — catch only `smtplib.SMTPException` / `OSError` | agent | false |
| 2 | Retry logged at info, final failure unlogged | `fix-levels` — warning per retry, error on exhausted failure | agent | false |
| 3 | Fixed 2s sleep vs backoff (reviewer, verdict valid) | `backoff` — exponential backoff with jitter, no sleep after last attempt | agent | false |
| 4 | `send()` result ignored | `report-failures` — collect failures, error summary, return count | agent | false |
| 5 | Filter in query (reviewer, verdict valid) | `repo-query` — add `repo.overdue_unpaid(today)` | agent | false |
| 6 | SMTP host hard-coded | `env-var` — `SMTP_HOST` env var with current default | agent | false |
| 7 | Sender hard-coded (depends on 6) | `env-var` — `SMTP_SENDER`; current value is an example.com placeholder | agent | false |
| 8 | String-concat message, Subject-only headers | `email-message` — `email.message.EmailMessage` + `send_message` | agent | false |
| 9 | Notifier selects and sends (depends on 5) | `repo-selects` — selection behind the repository interface | agent | false |
| 10 | No tests (reviewer, verdict valid) | `add-tests` — fake repo + faked SMTP, selection/retry cases | agent | false |
| 11 | `invoice.customer` can be None (reviewer, verdict valid) | `skip-and-warn` — guard, log warning, keep the run alive | agent | false |
| 12 | Reminder on every run | recommends `interval` (throttle, default 7 days) | undecided | **true** — "only the owner can make it: how often customers are chased for payment is a customer-facing product policy" |
| 13 | English-only reminders | recommends `localize` (stored language, English fallback) | undecided | **true** — "only the owner can make it: whether localisation is in scope for this PR or a follow-up is a priority call, and the text ships to customers" |
| 14 | Tenant setting name (depends on 12) | recommends `interval-days` (`overdue_reminder_interval_days`) | undecided | **true** — "follows issue 12" |
| 15 | Direct `time.sleep` | `inject-sleep` — sleep as constructor argument, tests pass a no-op | agent | false |

Agent decided 12 of 15; 3 go to the owner (12, 13, 14).

Origin verdicts: issues 3, 5, 10, 11 all `valid` (evidence in each `verdictReason`, `file:line` cited). Dependencies recorded: 7 → 6 (config mechanism), 9 → 5 (where selection lives), 14 → 12 (cadence model).

## Web research

Used: yes (WebSearch twice, WebFetch twice).

WebSearch queries:
1. `overdue invoice payment reminder email frequency best practice dunning cadence` (standard mode)
2. `should transactional billing emails be localized customer language best practice` (standard mode)

WebFetch URLs (pages actually opened, hence citable as sources):
1. https://quaderno.io/blog/invoicing/payment-reminder-messages/ — reminder cadence and over-reminding warning (source for issue 12)
2. https://blog.mailchannels.com/sending-multi-language-transactional-emails-at-scale-best-practices-for-global-platforms/ — saved locale, fallback, template strategy (source for issue 13)

Claims seen only in search summaries (engagelab, freshbooks, square, Chargebee, Paddle, Recurly day-counts and platform behaviour) were recorded in `recommendation.unverified` and kept out of `sources`, per section 9 of the skill.

## Subagents

None. All fifteen issues were decided in the main thread: thirteen were evident or local questions answered by `src/notify.py` (read in full during triage), and the remaining web research was light (two searches, two page opens), below the threshold where a batched subagent pays for itself.

## Skills consulted via the Skill tool

1. `mattpocock-skills:codebase-design` — named by `kinds/code-design.md`; consulted for issues 9 and 15 (deletion test, hypothetical seam, "accept dependencies, don't create them"). Named in both recommendations' reasons.
2. `wsbaser:architecture-fit` — named by `kinds/code-design.md` for boundary moves; consulted for issue 9 (verdict FITS for moving selection behind the repository). Named in issue 9's reason.

Skipped for evident code-design issues (5, 10), as `kinds/code-design.md` instructs.

## Files read

- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\SKILL.md`
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\references\ask-rule.md`
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\code-design.md` (frontmatter first, then full)
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\product.md` (frontmatter first, then full)
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\ui-ux.md` (frontmatter only; matched no issue)
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\review-page\references\record.md`
- `C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\fifteen-issues\review.json`
- `C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\fifteen-issues\src\notify.py`

The project root was also globbed for a `.claude/review/kinds/` override (none exists) and for test files (none exist — evidence for issue 10's verdict).

## Final check_record.py output

```
python <skills>/review-page/scripts/check_record.py <workspace>/review.json --stage decided
(no output)
exit=0
```

First run at `--stage decided` passed; no fix rounds were needed. The intake-stage check at the start also passed with no output.
