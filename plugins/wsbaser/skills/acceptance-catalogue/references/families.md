# Families, priorities and the catalogue file

Columns, in this order (a table with any other header is rejected):

Family | Layer | Priority | Oracle | Pages | Status | Run | Signed

## Status

- `no code`: the module has no endpoint, page or handler for it yet. The row stays so the gap is visible. Priority P9.
- `open`: named and approved, nothing prepared. Pages is empty.
- `prepared`: `acceptance-prepare` built the page; Pages is filled.
- `run`: a run exists; Run holds its id.
- `signed`: the tester signed it off; Signed holds the date.

## Family names

Lower-case, hyphenated, one scenario family per row, named for the user-visible outcome (`tax-card-monthly-preview`, not `PayrollCardInput`). Never rename a family once it is in a catalogue.

## Priority

- `P1`: the walking-skeleton family, and families with an oracle id whose failure means wrong money.
- `P2`: other implemented families that change state.
- `P3`: implemented display-only families.
- `P4`: settings and cosmetic.
- `P9`: `no code` rows.

Lower runs first. Ties go to the first row in file order, so the walking-skeleton family must be the first P1 row (`next --status open` names it).

## Layer and Oracle

Layer is a comma list of `api` and `ui`; `sql` steps ride with `api`. Oracle is a golden case id prefix (`rsk-2026`) or `—`. Pages stays empty until `acceptance-prepare` fills it.

## Coverage section

After the table, one bullet per family naming the code items it covers. An item counts as named when its identifier appears as a whole word in a table row or a bullet. Business rule ids (`BR-<n>`, from the module's `rules.md`) are items too: every rule verified at L3 or L4 must be named. A bullet for a family that is not a row is an error.

```text
## Coverage

- `family-name`: ItemOne, ItemTwo
```

## Layout file (`coverage.py --layout`)

JSON object, one key per category (`endpoints`, `validators`, `warnings`, `pages`, `dialogs`): `{"repo": "be"|"fe", "dirs": [repo-relative dirs], "glob": "**/*.cs", "pattern": "regex, group 1 = identifier"}`. File-stem categories (pages, dialogs) omit `pattern` and may use `require` (text the file must contain), `stem_contains`, `exclude_stem`. A missing directory or a category with zero items is exit 2. See the docstring in `scripts/coverage.py`.

## Worked example

```markdown
| Family | Layer | Priority | Oracle | Pages | Status | Run | Signed |
|---|---|---|---|---|---|---|---|
| tax-card-monthly-preview | api, ui | P1 | rsk-2026 | | open | | |
| overrides-and-reset | ui | P2 | — | | open | | |
| year-rollover | api | P9 | — | | no code | | |
```

## why.md shape

Title, then at most one page, plain language, no code references:

1. What the module does in the real world
2. Who does what each month
3. Why the numbers matter
