"""Render reconciliation.md from the oracle, the per-source drive results and the decisions."""


def _cell(v):
    return str(v).replace("|", "\\|").replace("\n", " ")


def _table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return lines


def _side(s):
    return f"{s['source']}={s['value']}"


def _decision_rows(decisions):
    rows = []
    for d in decisions:
        rows.append((", ".join(d.get("caseIds", [])), d["path"], _side(d["kept"]),
                     ", ".join(_side(o) for o in d["others"]), d["reason"]))
    return rows


def render_reconciliation(oracle, results, decisions, collisions, write, today):
    sources = oracle.get("sources", [])
    pure = oracle.get("pureCore") or {}
    pure_text = ".".join(str(pure[k]) for k in ("type", "method") if pure.get(k)) or "none"
    out = [f"# Reconciliation — {oracle.get('module', '')}", "",
           f"Date: {today} · Tie-breaker: {oracle.get('tieBreaker', 'none')} · Pure core: {pure_text}",
           "", "## Sources", ""]
    rows = []
    for s in sources:
        r = results.get(s["id"])
        if r is None:
            rows.append((s["id"], s.get("kind", ""), "skipped: not implemented", 0, 0, 0, 0))
        else:
            rows.append((s["id"], s.get("kind", ""), r.status, len(r.cases), r.fetched,
                         r.cached, len(r.errors)))
    out += _table(["Source", "Kind", "Status", "Cases", "Fetched", "Cached", "Errors"], rows)

    out += ["", "## Decisions", ""]
    if decisions:
        out += _table(["Cases", "Path", "Kept", "Others", "Reason"], _decision_rows(decisions))
    else:
        out.append("None.")

    out += ["", "## Undocumented disagreements", ""]
    undoc = [d for d in decisions if not d.get("documented")]
    if undoc:
        out += ["Check the driver before trusting these (design §8c item 6).", ""]
        out += _table(["Cases", "Path", "Kept", "Others", "Reason"], _decision_rows(undoc))
    else:
        out.append("None.")

    out += ["", "## Input collisions", ""]
    if collisions:
        out += ["One source gave different values for cases the input model cannot tell apart, "
                "so they were not reconciled. Extend the input model or the template to carry "
                "the difference.", ""]
        out += _table(["Source", "Path", "Cases"],
                      [(c["source"], c["path"],
                        ", ".join(f"{x['caseId']}={x['value']}" for x in c["cases"]))
                       for c in collisions])
    else:
        out.append("None.")

    out += ["", "## Errors", ""]
    errs = [(s["id"], e) for s in sources if s["id"] in results for e in results[s["id"]].errors]
    if errs:
        out += [f"- {_cell(sid)}: {_cell(e)}" for sid, e in errs]
    else:
        out.append("None.")
    invalid = list(getattr(write, "invalid", []))
    if invalid:
        out += ["", "Invalid cases (not written):", ""] + [f"- {_cell(e)}" for e in invalid]

    out += ["", "## Removed cases that had a known finding", ""]
    if write.removed_known:
        out += [f"- {_cell(cid)}: {_cell(k)}" for cid, k in write.removed_known]
    else:
        out.append("None.")

    out += ["", "## Fixtures", ""]
    frows = []
    for s in sources:
        r = results.get(s["id"])
        dates = sorted(c["retrievedAt"] for c in r.cases) if r else []
        if dates:
            span = dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
            frows.append((s["id"], span))
    if frows:
        out += _table(["Source", "Retrieved"], frows)
    else:
        out.append("None.")
    return "\n".join(out) + "\n"
