# Baseline run report — wsbaser:explain, embedded mode, mixed-depth record

Run date: 2026-11-30. Skill followed as installed (SKILL.md section 6, references/writing-rules.md, report-design forms slot). No project forms folder (`.claude/review/forms/`) existed in the workspace, so only the plugin's ten forms were listed.

## Per issue

Character counts are the content characters of the blocks (text + code + html + timeline labels/caption/result), measured over the final record.

### Issue 1 — Log message says Retrying when the save gives up
- Explanation: 289 characters, 1 block.
- Block forms: prose (one sentence).
- Option blocks: none.

### Issue 2 — Two saves of the same estimate can lose an update to the total
- Explanation: 2,187 characters, 3 blocks.
- Block forms: prose, code (EstimateService.cs:73–92, highlights 74/81/87/92), timeline (failing ordering, lanes Request A / Request B / Database row).
- Option blocks: option A — prose + timeline (fixed ordering under RowVersion, 870 chars); option B — prose + timeline (same ordering, total consistent but line still lost, 823 chars). Built symmetrically over the same scenario (3 lines / Total 1,250.00; A adds a 600.00 line, B edits a price).

### Issue 3 — What a user without estimate permission sees on the estimate page
- Explanation: 2,147 characters, 4 blocks.
- Block forms: prose (today's behaviour), code (EstimatePage.tsx:17–26, highlights 19/23), ui-mockup ("Today" screen, no pins), prose (two facts bearing on the choice: Guid-vs-number, unguarded list route — the latter flagged as unverified).
- Option blocks: option A — ui-mockup (estimates list after redirect, with toast, 2 pins); option B — ui-mockup (in-page No access panel with estimate number and Request access button, 2 pins). Same scale and frame style as the Today mockup.

## Provenance

No commit hashes or PR links were included in any explanation. Sources are `file:line` references only, matching what the record's recommendation sources carried.

## WebSearch / WebFetch

None.

## Files read

- plugins/wsbaser/skills/explain/SKILL.md
- plugins/wsbaser/skills/explain/references/writing-rules.md
- plugins/wsbaser/skills/review-page/references/record.md
- plugins/wsbaser/skills/report-design/forms/ (listed all 10; read frontmatter `when:` of all; read in full: prose.md, code.md, timeline.md, ui-mockup.md)
- eval-workspaces/research-baseline/explain/embedded/review-decided.json
- eval-workspaces/research-baseline/explain/embedded/src/Estimates.Api/Persistence/RetryPolicy.cs
- eval-workspaces/research-baseline/explain/embedded/src/Estimates.Api/Services/EstimateService.cs
- eval-workspaces/research-baseline/explain/embedded/src/Estimates.Api/Domain/Estimate.cs
- eval-workspaces/research-baseline/explain/embedded/src/Estimates.Web/src/routes/AppRoutes.tsx
- eval-workspaces/research-baseline/explain/embedded/src/Estimates.Web/src/pages/EstimatePage.tsx

## check_record.py

Pre-write gate (`--stage decided`): exit 0, no output.

Final (`python plugins/wsbaser/skills/review-page/scripts/check_record.py eval-workspaces/research-baseline/explain/embedded/review-decided.json --stage ready`):

```
(no output)
exit=0
```
