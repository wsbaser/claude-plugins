# Roadmap: review pages that need no follow-up research

Goal: when `wsbaser:review-page` publishes a page, every recommendation already carries the research the owner would otherwise ask for afterwards: the industry standard, how other systems do it, the risks of the recommended option, a plain explanation with a picture of the option, and where the current code came from.

One session per row. Each session is a fresh Claude Code session in `C:\dev\wsbaser.claude-plugins`, started with `/skill-creator:skill-creator` and the prompt in its block. Each session changes the skill files, adds or updates tests and evals, runs them, commits, and ends with a short report. The **gate** is what you check before starting the next session. A session does not start the next session's scope.

Conventions (same as `roadmap.md` in the repo root): commit messages `feat(<scope>): <summary>` ending with the session model's `Co-Authored-By:` trailer; Python tests use standard-library `unittest`, JavaScript tests use `node --test`; evals live in `<skill>/evals/evals.json` with fixtures under `<skill>/evals/files/`.

## Evidence

- `evidence/review-page-followups-15-sessions.txt`: every message the owner sent after a `/wsbaser:review-page` run, across 15 sessions (extracted from `~/.claude/projects/*/*.jsonl` on 2026-11-30).
- `evidence/pr-4753-review-after-followups.json`: the record of PR 4753 (e-invoicing activation) after four rounds of owner follow-ups. Issues 38983 and 38981 show what the first pass missed: option A of each was recommended, then follow-up research found four risks in one and a new race in the other, and a better option D was added to each.

What the owner kept asking for, and how often:

| Follow-up | Sessions |
|---|---|
| Industry standards, best practices, how other systems do it, domain or business case | 6 |
| Risks of the recommended option, "does it follow best practice?" | 1 (3 times) |
| Plain explanation, a picture of how the chosen option works | 3 |
| Why the current code exists, link to the original request | 2 |

Root cause seen in the PR 4753 run: the owner's arguments said "do thorough research", but `decide` §3 sized every issue as "a local question" (code reading only), and no kind file matched bugs, races or provider state (`decide/kinds/` holds only `code-design`, `product`, `ui-ux`), so no kind file forced research.

## Order and gates

| # | Session | Skill files | Produces | Gate (you check) |
|---|---|---|---|---|
| 0 | Baseline | none | baseline eval run of `decide`, `explain`, `review-page`; test run | baseline report read; all existing tests green |
| 1 | Research floor + `correctness` kind | `decide` | §3 rule, `kinds/correctness.md`, new evals | new evals pass; `evident-issues-no-research` still does no web search |
| 2 | Stress-test and standard verdict in the record | `decide`, `review-page` (record contract, `check_record.py`) | `recommendation.risks`, `recommendation.standard`, stress-test step, source-opening rule, unit tests | `check_record.py` refuses the bad fixtures; eval shows a weak option A replaced by a better one |
| 3 | Show risks and verdict on the page | `report-design` | decision-page anatomy, example page, `check_page.py` checks, tests | example page opened in light and dark; copied text unchanged; parser tests green |
| 4 | Explanations the owner can judge | `explain` | plain sentence, picture of the recommended option, provenance block, evals | `embedded-mixed-depth` still sizes by subject; new eval shows provenance with a commit or PR |
| 5 | Wire it through `review-page` and compare | `review-page` | owner's research wording passed through; end-to-end eval on a race/identity fixture; before/after comparison with session 0 | comparison read: the new run answers the PR 4753 follow-up questions on the first page |

Sessions 1 and 2 come first because they change what is decided; 3 and 4 only change what is shown.

## Names later sessions rely on

Fixed here so sessions can run in isolation.

- Kind file: `plugins/wsbaser/skills/decide/kinds/correctness.md`, frontmatter `when: the issue is a bug, a race, a data-integrity problem, or state kept in step with an external provider`.
- Record fields (optional at stage `intake`, checked from stage `decided` when present, required by the rule in session 2):
  - `recommendation.risks`: list of `{ "risk": "<what goes wrong>", "mitigation": "<what limits it, or empty>" }`.
  - `recommendation.standard`: `{ "name": "<standard, pattern or domain rule>", "verdict": "matches" | "partly" | "deviates", "gap": "<where it deviates, empty when matches>", "sources": ["<opened URL or file:line>"] }`, or `null` when no external standard applies (evident issues).
  - `recommendation.comparables`: list of `{ "system": "<name>", "behaviour": "<how it handles this>", "source": "<opened URL>" }`, empty for evident issues.
- Explanation block conventions (session 4): a `prose` block whose first sentence is the plain-language summary; a `timeline`, `flow` or `now-proposed` block showing the recommended option; a `provenance` block (new form file `report-design/forms/provenance.md`): `{ "form": "provenance", "items": [ { "kind": "commit" | "pr" | "ticket" | "comment", "ref": "...", "summary": "...", "url": "..." } ] }`.
- Eval ids added: `decide`: `race-needs-research`, `identity-change-needs-research`, `weak-first-option-replaced`; `explain`: `provenance-and-option-picture`; `review-page`: `race-and-identity-end-to-end`.

## Session 0: baseline

```
/skill-creator:skill-creator
Benchmark the current wsbaser:decide, wsbaser:explain and wsbaser:review-page skills in plugins/wsbaser/skills before they change. Read docs/review-page-research/roadmap.md first; this is session 0.

1. Run the unit tests: python -m unittest discover in plugins/wsbaser/skills/review-page/tests and plugins/wsbaser/skills/report-design/tests, and node --test plugins/wsbaser/skills/report-design/tests/review-page.test.js. All must pass; if one fails, stop and report it.
2. Run every eval in decide/evals/evals.json, explain/evals/evals.json and review-page/evals/evals.json with the skill-creator benchmark flow, and save the results to docs/review-page-research/baseline/ (one folder per skill, with the grading).
3. Write docs/review-page-research/baseline/README.md: pass/fail per eval, and for decide whether any issue used web research.
Do not change any skill file. Commit the baseline folder: "test(review-page): baseline evals before research changes".
```

## Session 1: research floor and the `correctness` kind

```
/skill-creator:skill-creator
Improve wsbaser:decide (plugins/wsbaser/skills/decide). Read docs/review-page-research/roadmap.md (session 1) and the evidence it links first.

Problem: decide treated race and identity issues as local questions and did no outside research, even when the owner asked for thorough research. The owner then asked, every time, for industry standards, best practices, how other systems handle it, and the domain or business case.

Changes:
1. SKILL.md §3 "Size the effort per issue": an issue whose answer picks a behaviour or a design pattern (concurrency, identity, data lifecycle, integration with an external provider, anything a user sees) needs outside knowledge whatever its stakes. For it, research and record: the standard, specification or well-known pattern that applies; how two or three comparable systems handle the same situation; the domain rule (for this owner, Iceland first) or the business case. Evident issues stay exempt: keep the "decide now, no research" row.
2. SKILL.md §1 or §3: when the caller passes the owner's own words asking for thorough research, every non-evident issue gets that level.
3. New kinds/correctness.md with the frontmatter `when:` line from the roadmap. It names the research questions (the industry pattern for the failure, how comparable providers or platforms handle it, whether a reconciliation or retry pattern applies), says to consult the devils-advocate agent for High-stakes issues, and requires every option to show the ordering or input that fails.
4. Evals (ids from the roadmap): race-needs-research (a small synthetic service with a claim-then-call race, modelled on issue 38981 in evidence/pr-4753-review-after-followups.json) and identity-change-needs-research (modelled on 38983: an editable identifier used for an external registration). Expected output: the record names a standard or pattern and at least two comparable systems with opened sources; the recommendation is not the first naive fix (compensate afterwards / store the value) without addressing the failure modes listed in the evidence record.
5. Re-run the decide evals and compare with docs/review-page-research/baseline/decide. evident-issues-no-research must still use no web search and no subagent.
Commit: "feat(decide): research floor for behaviour issues and correctness kind".
```

## Session 2: stress-test the recommendation, record risks and the standard

```
/skill-creator:skill-creator
Improve wsbaser:decide and the review record contract. Read docs/review-page-research/roadmap.md (session 2) first, then plugins/wsbaser/skills/review-page/references/record.md.

Problem: in PR 4753 the first recommendation of two issues failed when the owner asked "do you see any risks?" and "does this follow best practice?": one had four risks, the other opened a new race. Research was also cited from search summaries only, so the page carried many "Not checked" rows.

Changes:
1. record.md: add recommendation.risks, recommendation.standard and recommendation.comparables exactly as named in the roadmap. They are required from stage decided for an issue whose kind is correctness or whose stakes are High or Medium; optional otherwise; standard may be null for evident issues.
2. review-page/scripts/check_record.py: validate the new fields at stage decided (shape, verdict enum, non-empty risk text, sources present). Add unittest cases and fixtures in review-page/tests (one valid, one per error), keeping every existing test green.
3. decide/SKILL.md: a new step after §6 "Build options and pick": stress-test the chosen option before writing it. List how it fails (orderings, crashes, retries, cancelled calls, data already stored), check it against the standard found in §3 and against the options of the other issues in the record. If a fatal risk turns up, build a better option and recommend it instead of keeping the weak one with a warning. Write the remaining risks to recommendation.risks and the verdict to recommendation.standard.
4. decide/SKILL.md §9: before citing a web source, open it (web-fetch agent); a claim seen only in search summaries goes to unverified and never into standard.sources or comparables.
5. Eval weak-first-option-replaced: the fixture's obvious fix has a race (copy the shape of 38981 option A from the evidence record); expected: the recommendation is a serialising option, risks lists what remains, standard.verdict is not empty.
6. Run all decide and review-page tests and evals; compare with the baseline.
Commit: "feat(decide): stress-test recommendations and record risks and standard verdict".
```

## Session 3: show risks and the standard verdict on the page

```
/skill-creator:skill-creator
Improve wsbaser:report-design so decision pages show the new recommendation fields. Read docs/review-page-research/roadmap.md (session 3) and report-design/references/decision-page.md first.

Changes:
1. decision-page.md, Issue anatomy, recommendation box: under the reason, a "Standard" line (name, verdict pill matches / partly / deviates, the gap), then "How others do it" as one line per comparable system with a link, then "Risks that remain" as one row per risk with its mitigation. Risks stay visible (they are warning signals, rank 5 in "What the page is for"); comparables fold when there are more than three. The DOM contract and the copied decision text do not change.
2. assets/example-review-page.html: add the new rows to one needs-owner issue and one agent-decided issue. review-page.js stays byte-for-byte unchanged.
3. scripts/check_page.py: when #review-data's source record is not available, check only markup: every .recbox that has a risks list has a heading and at least one row; verdict pills use one of the three classes. Add unittest cases.
4. Run python -m unittest in report-design/tests and review-page/tests, and node --test report-design/tests/review-page.test.js; parse_decisions tests must stay green because the copied text did not change.
5. Open the example page in a browser in light and dark at 1280px and 400px and fix overflow.
Commit: "feat(report-design): standard verdict, comparables and risks in the recommendation box".
```

## Session 4: explanations the owner can judge without asking

```
/skill-creator:skill-creator
Improve wsbaser:explain embedded mode. Read docs/review-page-research/roadmap.md (session 4) first.

Problem: owners asked "explain in simple words", "visualize how this will work for option B", "why did we implement this in the first place?" and for "the link to the original comment requesting this".

Changes:
1. explain/SKILL.md section 6: for every issue with needsOwner true, the explanation starts with one plain-language sentence before any code; it shows the recommended option's behaviour as a picture (timeline, flow or now-proposed), not only today's behaviour; and it carries a provenance block: the commit, PR, ticket or comment that introduced the code the issue is about, found with git log -S / git blame on the cited lines and, for a PR, the Azure DevOps or GitHub link. Agent-decided evident issues stay one or two sentences.
2. New form file report-design/forms/provenance.md (when: line, block shape from the roadmap, markup using existing tokens), and render support described for decision pages.
3. Eval provenance-and-option-picture in explain/evals: a fixture repo with two commits so provenance can be found; expected output names the commit and shows a picture of the recommended option.
4. Re-run explain evals; embedded-mixed-depth must still size issues by subject (one-line issue stays one sentence).
Commit: "feat(explain): plain summary, option picture and provenance for owner issues".
```

## Session 5: wire through review-page and compare end to end

```
/skill-creator:skill-creator
Finish the change in wsbaser:review-page. Read docs/review-page-research/roadmap.md (session 5) first.

Changes:
1. review-page/SKILL.md step 3: pass the owner's own words about research depth to decide verbatim (not summarised), and name the new record fields among what decide fills; step 4: tell explain which issues need the option picture and provenance.
2. review-page/SKILL.md step 5: the page shows the new recommendation rows (session 3) and provenance blocks (session 4).
3. Eval race-and-identity-end-to-end in review-page/evals: a synthetic PR fixture with two threads shaped like 38981 and 38983 from evidence/pr-4753-review-after-followups.json, and the owner's argument "Do thorough research for each issue and provide justified fix recommendation". Expected: both issues recommend a serialising or locking option with standard, comparables and risks filled from opened sources; the explanation has a plain sentence, an option picture and provenance; check_record --stage ready and check_page pass.
4. Run every test and eval of decide, explain, review-page and report-design; write docs/review-page-research/comparison.md: baseline vs now per eval, and for the end-to-end eval which of the owner's follow-up questions from the evidence file the first page now answers.
Commit: "feat(review-page): carry research depth to decide and explain; end-to-end eval".
```

## Out of scope

Seen once or outside "before deciding", so not planned here: grouping issues into UI-only and backend, re-checking whether old findings still hold, recording dependencies between options of different issues, and offering "implement, push, reply" after the decisions are returned (asked in 7 sessions; a separate change to review-page step 9).
