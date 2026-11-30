# Run report — baseline eval of wsbaser:decide, case `dependent-pair`

Date: 2026-11-30. Skill run exactly as installed at `plugins/wsbaser/skills/decide/SKILL.md`. Record workspace: `eval-workspaces/research-baseline/decide/dependent-pair/review.json`.

## Per-issue decisions

### Issue 1 — Deleting a draft invoice: mark the row with deleted_at, or move it to an archive table

- Kind: `code-design` (matched `kinds/code-design.md`).
- Mode: `radio`, two real options: `soft-delete` (nullable `deleted_at` column) and `archive-table` (move rows to `invoices_archive` in one transaction).
- Recommendation: `soft-delete`, confidence high. One table and one list query means a single filter in a single place (locality per `mattpocock-skills:codebase-design`); an archive table doubles the schema surface and dangles foreign keys; PostgreSQL's partial-index "Exclude Uninteresting Values" idiom keeps the live list fast.
- needsOwner: **true** — "costly to reverse: either choice changes the invoices data shape, and switching later means a data migration" (ask-rule trigger 2: changes a data shape / schema / migration).
- Decision: `by: null, choice: null, status: undecided` — awaits the owner, recommendation preselected.

### Issue 2 — How the invoice list query leaves deleted drafts out

- Kind: `code-design`.
- Mode: `radio`, three options: `where-filter` (literal `WHERE deleted_at IS NULL` plus a partial index), `view` (`live_invoices` view), `no-filter` (nothing, valid only under the archive table).
- Recommendation: `where-filter`, confidence high. Follows issue 1's recommendation; smallest correct change for exactly one query; a view fails the deletion test with a single caller.
- `dependsOn`: `{ "issue": "1", "map": { "soft-delete": "where-filter", "archive-table": "no-filter" } }`.
- needsOwner: **true** — "follows issue 1" (dependent of a parent that needs the owner, per the ask rule and SKILL section 8).
- Decision: `by: null, choice: null, status: undecided`.

Neither issue has an `origin`, so no claim verdicts were written.

## Web research

WebFetch used once; WebSearch not used.

- WebFetch: `https://www.postgresql.org/docs/current/indexes-partial.html` — prompt asked whether the page documents partial indexes with a WHERE predicate and the exclude-uninteresting-rows idiom. It does (Example 11.2 on a `billed` flag); the page does not mention soft deletes, which is recorded in `recommendation.unverified` of issue 1. The page's caveat that a bind parameter does not match a partial-index predicate is carried into the `where-filter` option's Complexity attribute.

## Subagents

None. Two dependent issues sharing one research question were decided inline in the main thread, per SKILL section 4 (zero to three subagents typical for a list under ten).

## Skills consulted via the Skill tool

- `mattpocock-skills:codebase-design` — named by `kinds/code-design.md`; consulted once for both issues (shared question). Its locality / deletion-test / "one adapter means a hypothetical seam" framing shaped both recommendations.
- `wsbaser:architecture-fit` was **not** consulted: the kind file asks for it only when an option moves a boundary between layers, modules or services; neither option here does.

## Files read

- `plugins/wsbaser/skills/decide/SKILL.md`
- `plugins/wsbaser/skills/review-page/references/record.md`
- `plugins/wsbaser/skills/decide/references/ask-rule.md`
- `plugins/wsbaser/skills/decide/kinds/code-design.md` (frontmatter, then in full)
- `plugins/wsbaser/skills/decide/kinds/product.md` (frontmatter only)
- `plugins/wsbaser/skills/decide/kinds/ui-ux.md` (frontmatter only)
- `eval-workspaces/research-baseline/decide/dependent-pair/review.json`
- No `.claude/review/kinds/` folder exists in the project (checked; empty glob).

## check_record.py output

Intake gate (`--stage intake`, before deciding): no output, exit 0.

Final (`--stage decided`):

```
(no output)
exit=0
```
