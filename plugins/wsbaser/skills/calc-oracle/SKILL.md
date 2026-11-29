---
name: wsbaser:calc-oracle
description: Builds a module's golden oracle cases from its oracle.yaml. It drives the public calculators and worked examples the file declares, caches dated raw responses by input hash (an unchanged input is never fetched twice), reconciles the sources against the tie-breaker, and writes Golden/cases/*.json and Golden/reconciliation.md for the user to approve. Use for "/wsbaser:calc-oracle <module>", "refresh the oracle", "January rate refresh", "regenerate golden cases" or "a source changed".
---

# Calc oracle

Turn a module's `oracle.yaml` into golden cases the user can trust. `<base>` is this skill's directory. All scripts are stdlib Python 3.11 and need nothing from the environment.

Input: a module name (`/wsbaser:calc-oracle <module>`). Schemas: `<base>/references/oracle-yaml.md` (the file), `<base>/references/golden-case.md` (the case files), `<base>/references/drivers.md` (how each source kind is driven, and the designs not built yet).

## Steps

1. **Resolve the pack.** Run `python3 <base>/scripts/oracle.py --module <m> --root <repo root> --find`. It prints the `Golden/` directory whose `oracle.yaml` names the module (`<Golden>` below) and drives nothing. If it reports no pack (exit 2), stop and tell the user what was searched (root, module name); never invent a pack or an `oracle.yaml`.
2. **Check the schema.** `python3 <base>/scripts/check_oracle.py <Golden>/oracle.yaml` must print `OK: <n> sources`. If it reports errors, fix the YAML only when the user asked for that; otherwise report the errors and stop.
3. **Run the oracle.** `python3 <base>/scripts/oracle.py <Golden>` (online). Cache hits never refetch, so a re-run with unchanged inputs sends no request and rewrites no case file. Options: `--offline` (cache only), `--sources a,b` (some sources), `--today YYYY-MM-DD`. A new input is fetched once, with `delaySeconds` between requests.
4. **Read and report `Golden/reconciliation.md`:** cases per source; every reconciliation decision (kept value, other values, reason); disagreements not listed in `knownDisagreements` as probable driver bugs (do not paper over them: check the form mapping and number formats first); input collisions (one source, different values for cases the input model cannot tell apart; they are not reconciled); sources skipped and why (not implemented, offline, errors).
5. **The gate is the user.** They read `reconciliation.md` and approve the golden set. Never start `golden-tests` yourself.

## Rules

- No product code changes, no tickets, nothing environmental asked or stored.
- One request per case. Never delete a fixture. Never re-fetch an unchanged input; `drive` fetches a new input itself and never rewrites a fixture. `http_calculator.py record` replaces a fixture the user agrees is bad.
- Where sources differ, the tie-breaker's value stays; both values and the reason go into the case's `decisions` and into `reconciliation.md`.
- A failing or offline source keeps its old case files. `known` markers belong to `golden-tests`: preserve them, never set or clear them.
- Hand-entered rows: type the value from the source file into a `worked-example` source, with `sourceRef` (document, page, example number) and `retrievedAt`. Never from memory.
