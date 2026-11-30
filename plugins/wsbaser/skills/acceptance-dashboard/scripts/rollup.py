#!/usr/bin/env python3
"""Roll a module's catalogue, signed runs, findings and golden results into dashboard.json.

The catalogue is read only through acceptance-verify/scripts/catalogue.py. Only `signed`
rows read results; every other row shows its own status. No release verdict is computed,
no ticket is filed and the catalogue is never written. Shape: references/dashboard-json.md.

CLI:
    rollup.py <module> <catalogue.md> --results <dir> [--trx f] [--golden dir]
              [--state file] [--out dashboard.json] [--store file|db] [--save-snapshot]
Prints `<n> families, <m> findings (<k> open), <j> newly failing` (stdout; stderr when the
JSON itself goes to stdout because --out is left out). Bad input: `error: ...`, exit 2.
"""
import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "acceptance-verify" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalogue  # noqa: E402
import golden  # noqa: E402
import state as state_mod  # noqa: E402

SEVERITY_RANK = {"wrong money": 0, "wrong state": 1, "wrong message": 2, "cosmetic": 3}
STATE_RANK = {"open": 0, "known": 1, "dismissed": 2}
# Row result precedence: the first one any layer has wins.
ROW_PRECEDENCE = ("no-evidence", "stale-run", "fail", "pass")


class RollupError(ValueError):
    pass


def _layers(row):
    order = {name: i for i, name in enumerate(catalogue.LAYERS)}
    return sorted(catalogue.layers_of(row), key=lambda n: (order.get(n, len(order)), n))


def _folder(row, layer):
    """Results sub-folder of one layer: `<family>/<layer>` for a labelled page,
    `<family>` for a row's single unlabelled page."""
    try:
        catalogue.page_for(row, layer)
    except catalogue.CatalogueError:
        return Path(row.family) / layer  # no page for that layer: nothing there to find
    labelled = any((m := catalogue._LABEL.match(p)) and m.group(1).lower() == layer for p in row.pages)
    if not labelled and len(row.pages) == 1 and len(catalogue.layers_of(row)) == 1:
        return Path(row.family)
    return Path(row.family) / layer


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise RollupError(f"{path}: not valid JSON ({e})")


def _severity(sev, where):
    if sev not in SEVERITY_RANK:
        raise RollupError(f"{where}: unknown severity {sev!r} (one of: {', '.join(SEVERITY_RANK)})")
    return sev


def _findings_list(data, path):
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        data = data["findings"]
    if not isinstance(data, list) or not all(isinstance(f, dict) and f.get("id") for f in data):
        raise RollupError(f"{path}: expected a list of findings with ids")
    return data


def _golden_finding(f):
    return {
        "id": f["id"], "issue": f"{f.get('case', '')} {f.get('path', '')}".strip(),
        "severity": _severity(f.get("severity"), f"golden {f['id']}"),
        "case": f.get("case", ""), "path": f.get("path", ""),
        "expected": f.get("expected"), "actual": f.get("actual"), "where": f.get("where", ""),
        "goldenStatus": f.get("status", ""), "source": "golden", "family": None, "families": [],
        "bugDraft": {
            "summary": f"Bug: {f.get('case', '')} {f.get('path', '')}".rstrip(),
            "repro": f"Run the golden case `{f.get('case', '')}` and read `{f.get('path', '')}`.",
            "expected": f.get("expected"), "actual": f.get("actual"),
            "whereToStart": f.get("where", ""),
        },
    }


def _rate_text(g):
    if not g.get("available") or g.get("rate") is None:
        return "no golden results"
    return f"{g['agree']} of {g['total']} cases agree ({round(g['rate'] * 100)} %)"


def roll_up(catalogue_text, results_dir, golden_result, state, module, now):
    rows = catalogue.parse(catalogue_text)
    stored = state.get("findings") or {}
    for fid, rec in stored.items():
        st = rec.get("state") if isinstance(rec, dict) else None
        if st not in STATE_RANK:
            raise RollupError(f"state for {fid}: unknown state {st!r} (one of: {', '.join(STATE_RANK)})")
    snapshot = state.get("snapshot") or {}
    seen_ids = set(snapshot.get("findings") or [])
    seen_runs = snapshot.get("families") or {}
    results = Path(results_dir) if results_dir is not None else None
    warnings, slots, findings, origin = [], {}, {}, {}

    # Read evidence, signed rows only.
    for row in rows:
        if row.status != "signed":
            continue
        for name in _layers(row):
            folder = _folder(row, name)
            run_path = results / folder / "run.json" if results else None
            run = _read_json(run_path) if run_path and run_path.is_file() else None
            if run is not None and not isinstance(run, dict):
                raise RollupError(f"{run_path}: expected an object")
            slots[(row.family, name)] = (folder, run)
            if run is None:
                continue
            fpath = results / folder / "findings.json"
            if not fpath.is_file():
                continue
            for f in _findings_list(_read_json(fpath), fpath):
                _severity(f.get("severity"), f"{fpath}: {f['id']}")
                if f["id"] in findings:  # same finding seen from another layer: one entry
                    merged = findings[f["id"]]
                    merged["families"] += [x for x in f.get("families") or [] if x not in merged["families"]]
                    if SEVERITY_RANK[f["severity"]] < SEVERITY_RANK[merged["severity"]]:
                        merged["severity"] = f["severity"]
                    origin[f["id"]].append((row.family, name))
                    continue
                entry = copy.deepcopy(f)
                entry.update(source="acceptance", family=row.family, layer=name,
                             families=list(dict.fromkeys(f.get("families") or [row.family])))
                findings[f["id"]] = entry
                origin[f["id"]] = [(row.family, name)]

    for f in (golden_result or {}).get("findings") or []:
        if f["id"] not in findings:
            findings[f["id"]] = _golden_finding(f)

    for fid, f in findings.items():
        rec = stored.get(fid)
        if rec:
            f.update(state=rec["state"], ticket=rec.get("ticket", ""), reason=rec.get("reason", ""))
        else:
            gs = f.get("goldenStatus")
            f.update(state=gs if gs in STATE_RANK else "open", ticket="", reason="")
        f["isNew"] = fid not in seen_ids

    def failing_findings(family, name):
        own = [fid for fid, o in origin.items() if (family, name) in o]
        named = [fid for fid, o in origin.items() if family in findings[fid]["families"]
                 and all(fam != family for fam, _ in o)]
        return [fid for fid in own + named if findings[fid]["state"] == "open"]

    # Matrix.
    matrix, steps, next_runs = [], [], {}
    counts = {"families": len(rows), "byStatus": {s: 0 for s in catalogue.STATUSES},
              "signedPass": 0, "signedFail": 0, "signedNoEvidence": 0}
    for row in rows:
        counts["byStatus"][row.status] += 1
        layers = []
        for name in _layers(row):
            cell = {"layer": name, "state": row.status, "run": row.run or None, "artifact": None,
                    "audit": None, "flags": []}
            if row.status == "signed":
                folder, run = slots[(row.family, name)]
                key = f"{row.family}/{name}"
                if run is None:
                    cell["state"] = "no-evidence"
                    warnings.append(f"{key}: no-evidence (no {folder.as_posix()}/run.json)")
                else:
                    audit = run.get("audit") if isinstance(run.get("audit"), dict) else None
                    cell.update(run=run.get("id"), artifact=run.get("artifact"), audit=audit,
                                flags=[n for n, k in (("in-progress", "inProgress"), ("partial", "partial"))
                                       if run.get(k)])
                    next_runs[key] = run.get("id")
                    if run.get("id") != row.run:
                        cell["state"] = "stale-run"
                        warnings.append(f"{key}: stale-run (catalogue Run {row.run!r}, "
                                        f"run.json id {run.get('id')!r})")
                    elif failing_findings(row.family, name) or (audit or {}).get("notAPass", 0) > 0:
                        cell["state"] = "fail"
                    else:
                        cell["state"] = "pass"
                    if run.get("id") != seen_runs.get(key):
                        steps += [{"family": row.family, "layer": name, "run": run.get("id"), "step": s}
                                  for s in run.get("newlyFailing") or []]
            layers.append(cell)
        result = None
        if row.status == "signed":
            have = {c["state"] for c in layers}
            result = next((r for r in ROW_PRECEDENCE if r in have), "no-evidence")
            if not layers:
                warnings.append(f"{row.family}: signed row lists no layer; counted as no-evidence")
            if result == "pass":
                counts["signedPass"] += 1
            elif result == "fail":
                counts["signedFail"] += 1
            else:
                counts["signedNoEvidence"] += 1
        matrix.append({"family": row.family, "priority": row.priority, "oracle": row.oracle,
                       "status": row.status, "result": result, "layers": layers})

    ranked = sorted(findings.values(), key=lambda f: (SEVERITY_RANK[f["severity"]],
                                                      STATE_RANK[f["state"]], f["id"]))
    orphans = []
    for fid in sorted(set(stored) - set(findings)):
        rec = stored[fid]
        orphans.append({"id": fid, "state": rec["state"], "ticket": rec.get("ticket", ""),
                        "reason": rec.get("reason", ""), "updated": rec.get("updated", "")})
        warnings.append(f"orphan: state for {fid} ({rec['state']}) matches no current finding")

    g = dict(golden_result or {"available": False, "rate": None})
    g["rateText"] = _rate_text(g)
    if not g.get("available"):
        warnings.append("golden results unavailable: no TRX or golden findings given")
    elif g.get("rate") is None:
        warnings.append("golden results have no cases: no agreement rate")

    return {
        "module": module, "generated": now, "stateStore": "file",
        "counts": counts, "matrix": matrix, "golden": g, "findings": ranked, "orphans": orphans,
        "newlyFailing": {"steps": steps,
                         "findings": [f["id"] for f in ranked if f["isNew"] and f["state"] == "open"]},
        "warnings": warnings,
        "nextSnapshot": {"findings": sorted(findings), "families": next_runs},
    }


def summary(d):
    n_open = sum(1 for f in d["findings"] if f["state"] == "open")
    nf = d["newlyFailing"]
    return (f"{d['counts']['families']} families, {len(d['findings'])} findings ({n_open} open), "
            f"{len(nf['steps']) + len(nf['findings'])} newly failing")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Roll up a module's acceptance evidence into dashboard.json.")
    ap.add_argument("module")
    ap.add_argument("catalogue")
    ap.add_argument("--results", required=True)
    ap.add_argument("--trx")
    ap.add_argument("--golden")
    ap.add_argument("--state")
    ap.add_argument("--out")
    ap.add_argument("--store", choices=("file", "db"), default="file")
    ap.add_argument("--save-snapshot", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.save_snapshot and not a.state:
            raise RollupError("--save-snapshot needs --state")
        cat = Path(a.catalogue)
        if not cat.is_file():
            raise RollupError(f"{cat}: catalogue not found")
        results = Path(a.results)
        if not results.is_dir():
            raise RollupError(f"{results}: results folder not found")
        for p in (a.trx, a.golden):
            if p and not Path(p).exists():
                raise RollupError(f"{p}: not found")
        st = state_mod.load(a.state) if a.state else {"version": 1, "findings": {}, "snapshot": {}}
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        d = roll_up(cat.read_text(encoding="utf-8"), results, golden.load(a.trx, a.golden),
                    st, a.module, now)
        d["stateStore"] = a.store
        text = json.dumps(d, indent=2, ensure_ascii=False) + "\n"
        if a.out:
            out = Path(a.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
            print(summary(d))
        else:
            sys.stdout.write(text)
            print(summary(d), file=sys.stderr)
        if a.save_snapshot:
            snap = d["nextSnapshot"]
            state_mod.save(a.state, state_mod.with_snapshot(st, now, snap["findings"], snap["families"]))
    except (RollupError, catalogue.CatalogueError, golden.GoldenError, state_mod.StateError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
