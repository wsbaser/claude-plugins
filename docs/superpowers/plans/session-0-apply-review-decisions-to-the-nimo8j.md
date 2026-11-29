# Session 0: Apply Review Decisions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Record the review-page decisions in the harness design doc, and settle card N1 by renaming the `acceptance-run` skill to `acceptance-prepare` everywhere it is referenced.

**Architecture:** Documentation and a skill-folder rename only; no behaviour changes. The design doc stays the single source; the review page is never edited. The rename is one `git mv` plus textual reference updates, verified by grep and by importing `finish.py`.

**Tech Stack:** Markdown, git, Python 3 stdlib (import check only).

**Spec:** `roadmap.md` section "Session 0" (prompt block) and `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md`. Decomposition context (local only): `/projects/wsbaser.claude-plugins/specs/acceptance-harness-decomposition-plan.md`.

## Review store state (read at planning time, 2026-11-29)

Review page `https://claude.ai/artifact/FuYdKKwUCAWd94U7HVxWgb`, ArtifactData:
- `reviews` (7 docs, all `decision: accept`, `note: ""`, `choice: ""`): N1, N2, N3, S1, S2, S3, S4. Cards H*, P*, R*, V*, K*, C*, X*, B1 have no review doc: not reviewed, defaults stand.
- `suggestions`: empty.
- N1's options on the page: `acceptance-prepare` (marked recommended, the design's own proposal), `acceptance-author`, `acceptance-script`, `acceptance-page`. Accept with empty `choice` = the proposal as written stands, so **the settled name is `acceptance-prepare`**. No "change" or "reject" cards, so no other design text changes.

Task 1 re-reads the store; if it differs from the above (new verdicts, a `choice`, suggestions), apply the roadmap rules to the new state instead (change = rewrite with note; reject = remove idea and record the removal in §8 with date; each suggestion = design change or §9 entry with reason it waits) and report the difference.

## Global Constraints

- Design doc is the single source; never edit the review page (read-only ArtifactData calls only).
- Commit message: `feat(acceptance): apply review decisions to the harness design`, ending with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Dates in design doc entries: `2026-11-29`.
- Final report lists each card id with what changed in the doc, and the settled skill name.
- Rename scope (from roadmap): skill folder, its `name:` frontmatter, every reference in `acceptance-verify`'s `SKILL.md` and `references/`, relative paths in `acceptance-verify/scripts/finish.py` and `extract.py`, and `roadmap.md`.
- Out of scope: the localStorage key `'acceptance-run:'` in `acceptance-prepare/assets/template.js.txt` stays (changing it would orphan saved state of already-published pages); `.impeccable/config.json` reason string stays (historical owner brief). Both are noted in the report.

## Review Focus

- A leftover `acceptance-run` path in `finish.py` makes `import finish` fail (`build` import) — verified by the import check in Task 1.
- Docstring/prose still telling users to run `/wsbaser:acceptance-run` — caught by the residual grep.
- Roadmap sessions 3+ keep reading as the settled name — roadmap prompt blocks updated, not only the names list.
- Cards not reviewed must not be recorded as accepted — §8 entry names exactly N1, N2, N3, S1–S4.

---

### Task 1: Rename the skill to `acceptance-prepare`

**Files:**
- Rename: `plugins/wsbaser/skills/acceptance-run/` → `plugins/wsbaser/skills/acceptance-prepare/`
- Modify: `plugins/wsbaser/skills/acceptance-prepare/SKILL.md` (frontmatter `name:`, title/prose naming itself), `scripts/build.py` (docstring line 2), `plugins/wsbaser/skills/acceptance-verify/SKILL.md`, `acceptance-verify/references/results.md`, `acceptance-verify/scripts/finish.py:27`, `acceptance-verify/scripts/extract.py`

**Interfaces:**
- Produces: skill `wsbaser:acceptance-prepare`; path `plugins/wsbaser/skills/acceptance-prepare/scripts/build.py` (importable from `finish.py` via `parents[2] / "acceptance-prepare" / "scripts"`).

- [ ] **Step 1: Re-read the store** with ArtifactData `list` on collections `reviews` and `suggestions` (url above). Confirm it matches "Review store state"; otherwise follow the note under that heading.
- [ ] **Step 2: Baseline check.** Run `python -c "import sys; sys.path.insert(0,'plugins/wsbaser/skills/acceptance-verify/scripts'); import finish"`. Expected: no error.
- [ ] **Step 3: Rename.** `git mv plugins/wsbaser/skills/acceptance-run plugins/wsbaser/skills/acceptance-prepare`.
- [ ] **Step 4: Update references.** Replace `acceptance-run` with `acceptance-prepare` in the files listed above, except the `'acceptance-run:'` storage key in `assets/template.js.txt` (leave). In `SKILL.md` set `name: wsbaser:acceptance-prepare`; the heading `# Acceptance run` becomes `# Acceptance prepare`; keep the description's meaning but make clear it prepares the page and runs nothing (execution is `acceptance-verify`). Update the "companion skill" template path in `acceptance-verify/SKILL.md` to `../acceptance-prepare/assets/template.html`.
- [ ] **Step 5: Verify.**
  - `python -c "import sys; sys.path.insert(0,'plugins/wsbaser/skills/acceptance-verify/scripts'); import finish"` → no error.
  - `grep -rn "acceptance-run" plugins/` → only the `acceptance-run:` storage key line in `template.js.txt`.
  - `ls plugins/wsbaser/skills/acceptance-run` → No such file or directory.
- [ ] **Step 6: Do not commit yet** (single commit at the end of Task 2).

### Task 2: Record the decisions in the design doc and roadmap, then commit

**Files:**
- Modify: `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (header line 3, §1 line 13, §3 lines 42–43, §5 line 93, §5 line 115, §8, §8a line 168, §8b line 179)
- Modify: `roadmap.md` (lines 18, 38, 120, 125, 127, 134, 139, 235, 293, 324 and the Session 0 prompt's rename sentence)

**Interfaces:**
- Consumes: settled name `acceptance-prepare` from Task 1.

- [ ] **Step 1: Header.** Change the Status on line 3 to: `approved for planning; review page decisions applied 2026-11-29 (N1–N3, S1–S4 accepted; remaining cards not yet reviewed, defaults stand)`.
- [ ] **Step 2: Rename in the design doc.** Replace every `acceptance-run` with `acceptance-prepare`. Rewrite the two spots that discussed the proposal: §5 line 93 becomes `**acceptance-prepare** (renamed from acceptance-run, review card N1 accepted 2026-11-29: the skill prepares a page and runs nothing)`; §8b stage 3 command becomes `/wsbaser:acceptance-prepare payroll:<family>` with the parenthetical removed. §1 line 13 gains `(called acceptance-run before the rename)`.
- [ ] **Step 3: §8 decision entries** (append, dated lines in the section's existing style):
  - `Review of the design page, 2026-11-29: cards N1, N2, N3, S1, S2, S3, S4 accepted without change; no suggestions were added. Cards not yet reviewed (H, P, R, V, K, C, X, B groups) stand as written.`
  - `The skill acceptance-run is renamed acceptance-prepare (card N1, accepted with the recommended name, 2026-11-29). Its template's browser storage key keeps the old prefix so saved state of published pages survives.`
  - §9 gets no new entry (no suggestions); do not add one.
- [ ] **Step 4: Roadmap.** Replace `acceptance-run` with `acceptance-prepare` throughout, including skill paths in the Session 3 prompt. Line 38: replace the "renamed in session 0 if card N1 says so … read it as the settled name" parenthetical with `(renamed from acceptance-run in session 0, card N1)`. In the Session 0 prompt block, leave the instructions text intact except where the old name is mentioned conditionally ("if acceptance-run is renamed"), which stays as historical record — leave that sentence untouched, since it describes the task as given.
- [ ] **Step 5: Verify.**
  - `grep -n "acceptance-run" docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` → only the two intentional "renamed from"/"called … before" mentions and the §8 entry.
  - `grep -n "acceptance-run" roadmap.md` → only the line-38 "renamed from" note and the Session 0 prompt's own wording.
  - `git status --short` shows the rename plus the edited files and nothing else (plan file is already committed).
- [ ] **Step 6: Commit.**

```bash
git add -A plugins docs/superpowers/specs roadmap.md
git commit -m "feat(acceptance): apply review decisions to the harness design

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 7: Report** each card id (N1: rename applied; N2, N3, S1–S4: accepted, no doc change beyond §8 record) and the settled name `wsbaser:acceptance-prepare`.
