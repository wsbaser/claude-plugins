#!/usr/bin/env python3
"""Turn product failures into findings: one entry per issue, each with a bug draft.

finish.py calls build_findings() after the root causes are attached and writes the list to
results/findings.json. Only steps with status "fail" and cause "product" produce findings; the
verification reports them and never fixes or files anything.
"""
import re

SEVERITIES = ("wrong money", "wrong state", "wrong message", "cosmetic")
DEFAULT_SEVERITY = "wrong state"


def severity_of(sid, step):
    sev = step.get("severity") or DEFAULT_SEVERITY
    if sev not in SEVERITIES:
        raise ValueError(f"step {sid}: severity '{sev}' is not one of {', '.join(SEVERITIES)}")
    return sev


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def uniq(items):
    return list(dict.fromkeys(items))


def violates(data, sid, ac_ids):
    """The oracle of the step's key item, with its why; else the step's first AC."""
    for row in (data.get("key") or {}).get("rows") or []:
        if row.get("step") != sid:
            continue
        for item in row.get("items") or []:
            if item.get("oracle"):
                return {"kind": "oracle", "ref": item["oracle"], "text": item.get("why") or item.get("text") or ""}
    if ac_ids:
        ac = ac_ids[0]
        entry = (data.get("ac") or {}).get(ac)
        return {"kind": "ac", "ref": ac, "text": entry[0] if entry else ""}
    return None


def expected_actual(step):
    for c in step.get("checks") or []:
        if not c.get("ok"):
            return str(c.get("expected", "")), str(c.get("actual", ""))
    f = step.get("failure") or {}
    return str(f.get("expected", "")), str(f.get("actual", ""))


def evidence_links(sid, step):
    out = []
    for c in step.get("checks") or []:
        if not c.get("ok"):
            out.append({"step": sid, "kind": "check", "label": c.get("what", "")})
    for sh in step.get("shots") or []:
        if sh.get("src"):
            out.append({"step": sid, "kind": "shot", "src": sh["src"]})
    for h in step.get("http") or []:
        e = {"step": sid, "kind": "http", "label": f"{h.get('method', '')} {h.get('url', '')}".strip()}
        if h.get("full"):
            e["src"] = h["full"]
        out.append(e)
    for t in step.get("tables") or []:
        if isinstance(t, dict):
            out.append({"step": sid, "kind": "table", "label": t.get("title") or t.get("source") or ""})
    return out


def bug_draft(f, open_ref="", fix_summary=None):
    repro = f["repro"]
    lines = [f"Open {open_ref or 'the page under test'}", repro.get("instruction") or repro.get("title") or ""]
    lines += [f"{k}: {v}" for k, v in (repro.get("data") or {}).items()]
    numbered = "\n".join(f"{i}. {t}" for i, t in enumerate([t for t in lines if t], 1))
    where = f["where"] or ""
    start = where
    if fix_summary:
        start = (where + " - " if where else "") + fix_summary
    return {"summary": "Bug: " + f["issue"], "repro": numbered, "expected": f["expected"]["text"],
            "actual": f["actual"], "whereToStart": start}


def build_findings(data, steps, run):
    groups = {}
    for sid, st in steps.items():
        if st.get("status") != "fail" or st.get("cause") != "product":
            continue
        key = st.get("issue") or f"step-{sid}"
        groups.setdefault(key, []).append(sid)
    defs = {s["id"]: s for s in data.get("steps") or []}
    meta = data.get("meta") or {}
    out, used = [], set()
    for key, sids in groups.items():
        sevs = [severity_of(sid, steps[sid]) for sid in sids]
        first = sids[0]
        st = steps[first]
        issue = steps[first].get("issue") or key
        viol = next((v for v in (violates(data, s, defs.get(s, {}).get("ac") or []) for s in sids) if v), None)
        exp, act = expected_actual(st)
        src = ""
        if viol:
            src = f"{viol['kind']} {viol['ref']}" + (f": {viol['text']}" if viol["text"] else "")
        vals = {}
        for s in sids:
            vals.update(steps[s].get("values") or {})
        fl = st.get("failure") or {}
        rc = next((steps[s]["failure"]["rootCause"] for s in sids
                   if (steps[s].get("failure") or {}).get("rootCause")), None)
        fix = next((steps[s]["failure"]["fix"] for s in sids
                    if (steps[s].get("failure") or {}).get("fix")), None) or {}
        where = fl.get("where") or next((steps[s]["failure"]["where"] for s in sids
                                         if (steps[s].get("failure") or {}).get("where")), None)
        fams = [meta["family"]] if meta.get("family") else []
        for s in sids:
            fams += (steps[s].get("failure") or {}).get("affects") or []
        base = (slug(issue) if st.get("issue") else "") or f"step-{first}"
        fid, n = base, 1
        while fid in used:
            n += 1
            fid = f"{base}-{n}"
        used.add(fid)
        entry = {
            "id": fid,
            "issue": issue,
            "severity": max(sevs, key=lambda v: -SEVERITIES.index(v)),
            "steps": sids,
            "violates": viol,
            "expected": {"text": exp, "source": src},
            "actual": act,
            "repro": {"step": first, "title": defs.get(first, {}).get("t", ""),
                      "instruction": defs.get(first, {}).get("d", ""), "data": vals},
            "evidence": [e for s in sids for e in evidence_links(s, steps[s])],
            "where": where,
            "families": uniq(fams),
            "rootCause": (rc or {}).get("summary") if isinstance(rc, dict) else None,
        }
        entry["bugDraft"] = bug_draft(entry, meta.get("appBase") or meta.get("ticketUrl") or "", fix.get("summary"))
        out.append(entry)
    return sorted(out, key=lambda e: SEVERITIES.index(e["severity"]))
