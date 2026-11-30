#!/usr/bin/env python3
"""Merge an automated run into the run data, build the page and plan the publish.

Usage: python finish.py <workdir>                    build the page and plan the publish
       python finish.py <workdir> --mark-published   after every publish batch succeeded

Publish after every phase with "inProgress": true in run.json, and once more at the end without it.
--mark-published records what was sent in published.json (path and SHA-1), so the next publish sends
only new or changed files and never removes the same file twice.

Reads   <workdir>/run-data.json            (from extract.py)
        <workdir>/results/run.json         (run-level facts, videos)
        <workdir>/results/steps/<id>.json  (one file per step)
        <workdir>/results/rca.json         (root cause and proposed fix per failed issue; optional while in progress)
Writes  <workdir>/run-data.final.json
        <workdir>/results/findings.json    (one entry per product issue, with a bug draft)
        <workdir>/<ticket>-acceptance.html
        <workdir>/publish.json             (file_path, root and the files batches for the Artifact tool)

A run.json with "partial": true re-runs only some steps: the earlier results of
the other steps, and their already-published evidence, are kept.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "acceptance-prepare" / "scripts"))
import build  # noqa: E402  (the shared page builder and validator)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402  (evidence grades)
import findings  # noqa: E402  (bug drafts)
import regression  # noqa: E402  (newly failing / passing)

MAX_FILE = 15 * 1024 * 1024
MAX_BATCH_FILES = 250
MAX_BATCH_BYTES = 12 * 1024 * 1024  # larger single publishes failed with ECONNRESET


def files_of(results):
    """Every evidence file a results object points at."""
    out = set()
    for v in results.get("videos") or []:
        if v.get("src"):
            out.add(v["src"])
    for r in (results.get("steps") or {}).values():
        out.update(sh["src"] for sh in r.get("shots") or [] if sh.get("src"))
        out.update(h["full"] for h in r.get("http") or [] if h.get("full"))
        if (r.get("video") or {}).get("src"):
            out.add(r["video"]["src"])
    return out


def sha1(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def manifest(wd):
    f = wd / "published.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"files": {}, "removed": []}


def mark_published(wd):
    plan = json.loads((wd / "publish.json").read_text(encoding="utf-8"))
    m = manifest(wd)
    for b in plan["batches"]:
        for path, src in b.items():
            if src is None:
                m["removed"].append(path)
                m["files"].pop(path, None)
            else:
                m["files"][path] = sha1(wd / src)
    m["removed"] = sorted(set(m["removed"]))
    (wd / "published.json").write_text(json.dumps(m, indent=1), encoding="utf-8", newline="\n")
    final = wd / "run-data.final.json"
    if final.is_file():
        res = json.loads(final.read_text(encoding="utf-8")).get("results") or {}
        if res.get("run") and not res["run"].get("inProgress"):
            regression.snapshot(wd, res["run"], res.get("steps") or {})
    print(f"published.json: {len(m['files'])} files live")


def tally(results):
    c = {}
    for r in (results.get("steps") or {}).values():
        c[r.get("status")] = c.get(r.get("status"), 0) + 1
    return c


def attach_rca(wd, steps, new_steps, in_progress):
    """Copy each root cause and proposed fix from results/rca.json onto the failure of every step it names.
    A final build refuses a product failure of this run that has none (references/root-cause.md)."""
    f = wd / "results" / "rca.json"
    entries = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
    ok = True
    if audit.node_has_credential(entries):
        print("error: results/rca.json: a credential-looking string in the root-cause analysis")
        return False
    if not isinstance(entries, list):
        print("error: results/rca.json must be a list of entries")
        return False
    for i, e in enumerate(entries):
        where = f"rca.json entry {i + 1}" + (f" ({e.get('issue')})" if e.get("issue") else "")
        ids = set(e.get("steps") or [])
        if e.get("issue"):
            hit = {sid for sid, r in steps.items() if r.get("issue") == e["issue"]}
            if not hit:
                print(f"error: {where}: no step has issue '{e['issue']}'")
                ok = False
            ids |= hit
        if not ids:
            print(f"error: {where}: names no steps (give 'issue' or 'steps')")
            ok = False
        for sid in sorted(ids):
            r = steps.get(sid)
            if r is None:
                print(f"error: {where}: no result for step {sid}")
                ok = False
                continue
            if r.get("status") != "fail":
                print(f"error: {where}: step {sid} did not fail")
                ok = False
                continue
            fl = r.setdefault("failure", {})
            fl["rootCause"] = e.get("rootCause")
            fl["fix"] = e.get("fix")
            if e.get("affects"):
                fl["affects"] = list(e["affects"])
            if not fl.get("where") and (e.get("rootCause") or {}).get("where"):
                fl["where"] = e["rootCause"]["where"][0]
    if not in_progress:
        missing = [sid for sid, r in new_steps.items()
                   if r.get("status") == "fail" and r.get("cause") == "product"
                   and not (steps.get(sid, {}).get("failure") or {}).get("rootCause")]
        if missing:
            print("error: product failures without a root cause in results/rca.json: " + ", ".join(missing)
                  + " (SKILL.md section 5, references/root-cause.md)")
            ok = False
    return ok


def main():
    if len(sys.argv) == 3 and sys.argv[2] == "--mark-published":
        return mark_published(Path(sys.argv[1]).resolve())
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    wd = Path(sys.argv[1]).resolve()
    data = json.loads((wd / "run-data.json").read_text(encoding="utf-8"))
    prev = data.get("results") or {}
    run = json.loads((wd / "results" / "run.json").read_text(encoding="utf-8"))
    partial = bool(run.pop("partial", False)) and bool(prev)
    # The page's own link feeds its "Copy fix prompt" buttons; keep it across runs.
    if not run.get("artifact") and (prev.get("run") or {}).get("artifact"):
        run["artifact"] = prev["run"]["artifact"]

    audits = audit.audit_workdir(wd, run)
    leaked = [sid for sid, a in audits.items() if any(r["code"] == "credential" for r in a["reasons"])]
    for sid in leaked:
        print(f"error: step {sid}: a credential-looking string in the evidence")
    if leaked:
        sys.exit(1)

    new_steps = {}
    for f in sorted((wd / "results" / "steps").glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        new_steps[r.pop("id", f.stem)] = r
    steps = dict(prev.get("steps") or {}) if partial else {}
    steps.update(new_steps)
    order = {s["id"]: i for i, s in enumerate(data["steps"])}
    steps = dict(sorted(steps.items(), key=lambda kv: order.get(kv[0], 1e9)))
    if not attach_rca(wd, steps, new_steps, run.get("inProgress")):
        sys.exit(1)

    values = dict(prev.get("values") or {}) if partial else {}
    for r in steps.values():
        values.update(r.get("values") or {})
    records = [dict(x, step=x.get("step", sid)) for sid, r in steps.items() for x in r.get("records") or []]
    videos = list(run.pop("videos", []))
    if partial:
        used = {r["video"]["id"] for r in steps.values() if (r.get("video") or {}).get("id")}
        have = {v["id"] for v in videos}
        videos += [v for v in prev.get("videos") or [] if v["id"] in used and v["id"] not in have]

    previous = []
    if prev.get("run") and prev["run"].get("id") != run.get("id"):
        t = tally(prev)
        previous = [{"id": prev["run"]["id"], "finished": prev["run"].get("finished"),
                     "pass": t.get("pass", 0), "fail": t.get("fail", 0), "blocked": t.get("blocked", 0)}]
        previous += (prev["run"].get("previous") or [])[:4]
    if previous:
        run["previous"] = previous

    run["audit"] = audit.summarize(steps)
    base_id, base_steps = regression.baseline(wd, prev, run.get("id"))
    run.update(regression.diff(base_steps, {sid: r.get("status") for sid, r in steps.items()}))
    snap = regression.read_snapshot(wd)
    base_run = snap if snap and snap["id"] == base_id else (prev.get("run") or {})
    run["diffBase"] = {"id": base_id, "finished": base_run.get("finished")} if base_id else None
    try:
        found = findings.build_findings(data, steps, run)
    except ValueError as e:
        sys.exit(f"error: {e}")
    results = {"run": run, "values": values, "videos": videos, "records": records, "steps": steps, "findings": found}
    data["results"] = results
    live = manifest(wd)
    published = (files_of(prev) if partial else set()) | set(live["files"])
    page = wd / f"{data['meta']['ticket']}-acceptance.html"
    if not build.build(data, page, published):
        sys.exit(1)
    (wd / "results" / "findings.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (wd / "run-data.final.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")

    wanted = files_of(results)
    # Send what is new or changed since the last publish of this run; the rest is already in the artifact.
    send = sorted(p for p in wanted if (wd / p).is_file() and live["files"].get(p) != sha1(wd / p)
                  and not (partial and p in files_of(prev) and p not in live["files"]))
    remove = sorted((files_of(prev) | set(live["files"])) - wanted - set(live["removed"]))
    too_big = [p for p in send if (wd / p).stat().st_size > MAX_FILE]
    if too_big:
        sys.exit("error: over 15 MB, split or re-take: " + ", ".join(too_big))

    batches, cur, size = [], {}, 0
    for p in send:
        n = (wd / p).stat().st_size
        if cur and (len(cur) >= MAX_BATCH_FILES or size + n > MAX_BATCH_BYTES):
            batches.append(cur)
            cur, size = {}, 0
        cur[p] = p
        size += n
    if cur or remove:
        batches.append(cur)
    for p in remove:
        batches[0][p] = None
    total = sum((wd / p).stat().st_size for p in send)
    plan = {"file_path": str(page), "root": str(wd), "batches": batches}
    (wd / "publish.json").write_text(json.dumps(plan, indent=1), encoding="utf-8", newline="\n")

    t = tally(results)
    print(f"results: " + ", ".join(f"{n} {k}" for k, n in t.items()) + (" (partial re-run)" if partial else ""))
    a = run["audit"]
    print(f"audit: {a['valid']} valid, {a['weak']} weak, {a['invalid']} invalid")
    print(f"findings: {len(found)}")
    print(f"diff: {len(run['newlyFailing'])} newly failing, {len(run['newlyPassing'])} newly passing"
          + (f" (against {base_id})" if base_id else " (no earlier run)"))
    print(f"publish: {len(send)} files, {total / 1048576:.1f} MB in {len(batches)} batch(es)"
          + (f"; removes {len(remove)} files of the earlier run" if remove else ""))
    print(f"plan: {wd / 'publish.json'}" + ("  (run in progress)" if run.get("inProgress") else ""))
    print("after the batches succeed: python finish.py <workdir> --mark-published")


if __name__ == "__main__":
    main()
