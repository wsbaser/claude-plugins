#!/usr/bin/env python3
"""Write results/steps/<id>.json from what the page helper returned, plus a few fields you add.

Usage: python step.py <workdir> <run-id> <step-id> [--layer api|sql|ui] [--key N[,N…]] [--ok N[,N…]] [--draft <file>]
                      [--schema <file|dir>] [--fe <dir>]

Modes by layer (the step's `layer` in run-data.json; --layer must agree with it; no layer means ui):
  ui   shots, the clip, recorded actions: as below
  api  no clip and no shots needed; the step's `http` is the proof (raw calls plus the draft's `calls`)
  sql  no clip; the proof is a draft `tables` entry whose source starts with "SQL:" (rows read with
       verify-backend's api.py sql); the first one is marked key

Reads   <workdir>/results/raw/<id>.json     what `window.__av.end()` returned, saved with evaluate_script's filePath
        <workdir>/results/drafts/<id>.json  optional (or --draft): fields you write yourself — summary, cause,
                                            failure, issue, actions, console, values, records, notes, captions
        <workdir>/run-data.json             to map answer-sheet checks to their ACs
        <workdir>/evidence/<run-id>/<id>-*.webp and (ui steps only) <id>.mp4, found by name
Writes  <workdir>/results/steps/<id>.json, and full response bodies under evidence/

Fills in by itself, unless the draft says otherwise:
  status   pass when every check holds, fail when one does not ("blocked"/"manual"/"skip" only from the draft)
  method   asserted when there are checks (contract checks included)
  acs      one verdict per AC when the checks carry an `ac` (from key.colAc) and the step covers several ACs;
           counted after the contract check, whose failed checks (no `ac`) fail every covered AC
  shots    every <id>-<n>.webp in order; captions from the draft's "captions" list; the first one is the proof
  video    ui steps only: <id>.mp4 with dur = ms / 1000
  http     the step's API calls (raw + draft `calls`, redacted, excerpted), --key / --ok as in http_evidence.py;
           a draft's own `http` list wins, keeping only method, url, status, ms, req, res, full, key and ok
  layer    api, sql or ui
  contract ui steps only: every call checked against the request-contract schema (--schema, else
           <workdir>/schema/*.json) with scripts/contract.py; sets contractChecked and `contract`, and each
           violation adds a failed check and fails the step (cause product unless the draft says known,
           failure.where = the FE Infrastructure service found under --fe). No schema: unchecked, a needs line.
           On ui steps only this check sets contractChecked: a draft's contractChecked is dropped (api and sql
           steps keep the draft's). A body capture.js cut at 200000 chars is listed, not checked.
  backend  whether the real backend answered the request the step checks and its set-up: the draft's
           `backend` ({"request": "real|mocked", "setup": "real|mocked", "why": "…",
           "mocks": {"request": ["GET /x -> 1"], "setup": […]}}), else both real for a pass or fail. A step
           whose `workarounds` name a run workaround of kind "mock" (results/run.json) must mark a part mocked;
           a mocked part needs a short `why` and its calls under `mocks`.
Prints the step's status and anything the reader would miss (a failed step without a cause or summary).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract  # noqa: E402
from http_evidence import entries, scrub, scrub_url  # noqa: E402

HTTP_KEYS = ("method", "url", "status", "ms", "req", "res", "full", "key", "ok")


def draft_http(e):
    """A draft's own `http` entry: only the known keys, every text in them redacted."""
    if not isinstance(e, dict):
        return scrub(e) if isinstance(e, str) else e
    out = {}
    for k in HTTP_KEYS:
        if k not in e:
            continue
        v = e[k]
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        if isinstance(v, str):
            v = scrub(scrub_url(v) if k == "url" else v)
        out[k] = v
    return out


def nums(args, flag):
    if flag in args:
        return {int(x) for x in args[args.index(flag) + 1].split(",") if x}
    return set()


def opt(args, flag):
    return args[args.index(flag) + 1] if flag in args else None


LAYERS = ("api", "sql", "ui")
BACKEND_PARTS = ("request", "setup")  # each "real" or "mocked"


def mock_workarounds(wd):
    """Names of the run's workarounds that may answer in place of the server: kind "mock", or no kind
    (an undeclared workaround is treated as a mock, so it cannot pass as the real backend)."""
    p = wd / "results" / "run.json"
    if not p.is_file():
        return set()
    run = json.loads(p.read_text(encoding="utf-8"))
    return {w.get("name") for w in run.get("workarounds") or [] if isinstance(w, dict) and w.get("kind") != "patch"}


def backend_of(draft, status, mocks_used, sid):
    """The step's backend record and the lines to print. A pass or fail always gets one."""
    b = draft.get("backend")
    if b is None:
        if status not in ("pass", "fail"):
            return None, []
        if mocks_used:
            return None, [f"  needs: backend: workarounds {sorted(mocks_used)} answer in place of the server; set "
                          f"backend.request and backend.setup (real or mocked), backend.why and backend.mocks in "
                          f"results/drafts/{sid}.json"]
        return {"request": "real", "setup": "real"}, []
    if not isinstance(b, dict):
        sys.exit(f"error: step {sid}: backend must be an object with request and setup")
    b = dict(b)
    b.setdefault("setup", "real")
    # Mocked calls and the reason end up on a shared page: redact them like the step's http entries.
    if isinstance(b.get("why"), str):
        b["why"] = scrub(b["why"])
    if isinstance(b.get("mocks"), dict):
        b["mocks"] = {k: [scrub(scrub_url(x)) if isinstance(x, str) else x for x in v] if isinstance(v, list) else v
                      for k, v in b["mocks"].items()}
    for part in BACKEND_PARTS:
        if b.get(part) not in ("real", "mocked"):
            sys.exit(f"error: step {sid}: backend.{part} must be real or mocked")
    lines = []
    mocked = [part for part in BACKEND_PARTS if b[part] == "mocked"]
    if not mocked and mocks_used:
        lines.append(f"  needs: backend: request and setup are real but workarounds {sorted(mocks_used)} are mocks; "
                     f"mark the part they answered as mocked")
    if mocked and not str(b.get("why") or "").strip():
        lines.append("  needs: backend.why: one short sentence on why the real backend could not be used")
    for part in mocked:
        if not (b.get("mocks") or {}).get(part):
            lines.append(f"  needs: backend.mocks.{part}: the mocked calls and what they answered "
                         f"(\"GET /x -> 1 (on)\")")
    return b, lines


def schema_path(wd, flag):
    """--schema, else <workdir>/schema/ when it holds *.json, else None."""
    if flag:
        return Path(flag)
    d = wd / "schema"
    return d if d.is_dir() and any(d.glob("*.json")) else None


def route_of(schemas, name):
    """The schema route dict named "<METHOD> <template>" by a violation."""
    method, _, path = name.partition(" ")
    return next((rt for s in schemas for rt in s.get("routes", [])
                 if rt.get("method", "*") == method and rt.get("path") == path), None)


def contract_check(r, draft, calls, wd, schema_flag, fe):
    """Check the step's calls against the contract; returns the lines to print."""
    path = schema_path(wd, schema_flag)
    if path is None:
        return ["  needs: schema: no contract schema found; emit it with scripts/contract_schema "
                "(references/contract-check.md) and pass --schema"]
    try:
        schemas = contract.load_schema(path)
    except ValueError as e:
        sys.exit(f"error: {e}")
    if not schemas:
        sys.exit(f"error: {path}: no *.json contract schema")
    res = contract.check_calls(schemas, calls)
    r["contractChecked"] = True
    r["contract"] = res
    viol = res["violations"]
    lines = [f"  contract: {res['checked']} checked, {len(viol)} violations, {len(res['unmatched'])} unmatched "
             f"({res['schema']})"] + [f"  contract: {v['message']}" for v in viol]
    lines += [f"  contract: body of {name} cut at {contract.CAPTURE_MAX} chars, not checked"
              for name in res.get("uncheckedBodies", [])]
    if not viol:
        return lines
    for v in viol:
        r["checks"].append({"what": f"Request contract: {v['route']} {v['at']}", "expected": v["expected"],
                            "actual": v["actual"], "ok": False, "how": f"scripts/contract.py against {res['schema']}"})
    first = viol[0]
    r["status"] = "fail"
    if draft.get("cause") != "known":
        r["cause"] = "product"
    route = route_of(schemas, first["route"])
    where = contract.find_service(fe, route) if fe and route else None
    if not where:
        where = (f"7c.FrontEnd.Infrastructure: no service found for {first['route']}" if fe
                 else "7c.FrontEnd.Infrastructure (pass --fe to locate the service)")
    own = draft.get("failure") if isinstance(draft.get("failure"), dict) else {}
    failure = {"expected": first["expected"], "actual": first["actual"],
               "diagnosis": "Request contract: " + "; ".join(v["message"] for v in viol), **own}
    if not own.get("where"):
        failure["where"] = where
    r["failure"] = failure
    return lines


def step_layer(step, flag):
    """The step's layer: the declared one, else ui. A --layer flag must agree with a declared layer."""
    declared = step.get("layer")
    if flag is not None and flag not in LAYERS:
        sys.exit(f"error: unknown layer {flag!r}; use one of {', '.join(LAYERS)}")
    if declared is not None and declared not in LAYERS:
        sys.exit(f"error: step {step.get('id')} has unknown layer {declared!r}; use one of {', '.join(LAYERS)}")
    if declared and flag and flag != declared:
        sys.exit(f"error: step {step['id']} is layer {declared}; --layer {flag} does not match")
    return declared or flag or "ui"


def main():
    a = sys.argv
    if len(a) < 4:
        sys.exit(__doc__)
    wd, run_id, sid = Path(a[1]), a[2], a[3]
    raw_p = wd / "results" / "raw" / f"{sid}.json"
    raw = json.loads(raw_p.read_text(encoding="utf-8")) if raw_p.is_file() else {}
    if isinstance(raw, dict) and "result" in raw and "checks" not in raw:
        raw = raw["result"]
    draft_p = Path(opt(a, "--draft")) if opt(a, "--draft") else wd / "results" / "drafts" / f"{sid}.json"
    draft = json.loads(draft_p.read_text(encoding="utf-8")) if draft_p.is_file() else {}
    data = json.loads((wd / "run-data.json").read_text(encoding="utf-8"))
    step = next((s for s in data["steps"] if s["id"] == sid), None)
    if not step:
        sys.exit(f"error: no step {sid} in run-data.json")
    layer = step_layer(step, opt(a, "--layer"))

    checks = draft.get("checks") or raw.get("checks") or []
    r = {"id": sid, "layer": layer}
    if raw.get("started"):
        r["started"] = raw["started"]
    if raw.get("ms"):
        r["ms"] = raw["ms"]
    r["checks"] = checks
    if "status" in draft:
        r["status"] = draft["status"]
    elif checks:
        r["status"] = "pass" if all(c.get("ok") for c in checks) else "fail"
    else:
        r["status"] = "manual"
    r["method"] = None  # set after the contract check; kept here so the step file's key order stays the same

    ev = wd / "evidence" / run_id
    caps = draft.get("captions") or []
    kinds = draft.get("kinds") or []
    shots = []
    pat = re.compile(rf"^{re.escape(sid)}-(\d+)\.webp$")
    for f in sorted((p for p in ev.glob(f"{sid}-*.webp") if pat.match(p.name)), key=lambda p: int(pat.match(p.name).group(1))):
        i = len(shots)
        sh = {"src": f"evidence/{run_id}/{f.name}", "cap": caps[i] if i < len(caps) else "",
              "kind": kinds[i] if i < len(kinds) else ("proof" if i == 0 else "context")}
        shots.append(sh)
    for sh, extra in zip(shots, draft.get("shotMeta") or []):
        sh.update(extra)  # at, url
    if shots:
        r["shots"] = shots
    clip = ev / f"{sid}.mp4"
    if layer == "ui" and clip.is_file() and raw.get("ms"):
        r["video"] = {"src": f"evidence/{run_id}/{clip.name}", "dur": round(raw["ms"] / 1000, 1)}

    calls = (raw.get("calls") or []) + (draft.get("calls") or [])
    if calls:
        r["http"] = entries(calls, wd, run_id, sid, nums(a, "--key"), nums(a, "--ok"))

    # What the runner did: the helper's recorded actions, unless the draft gives its own list.
    if raw.get("actions"):
        r["actions"] = raw["actions"]
    for k in ("cause", "summary", "failure", "issue", "actions", "console", "tables", "records", "values", "notes", "retry", "workarounds", "severity", "contractChecked"):
        if k == "contractChecked" and layer == "ui":
            continue  # a ui step's contractChecked is step.py's own: only a real check sets it
        if k in draft:
            r[k] = draft[k]
    mocks_used = set(r.get("workarounds") or []) & mock_workarounds(wd)
    backend, backend_lines = backend_of(draft, r["status"], mocks_used, sid)
    if backend:
        r["backend"] = backend
    if draft.get("http"):  # the draft's own entries win, but never skip the redaction
        r["http"] = [draft_http(e) for e in draft["http"]]
    contract_lines = []
    if layer == "ui":
        # The calls as the step file shows them: redacted, so no message can quote a credential.
        if draft.get("http"):
            checked = [{"method": e.get("method"), "url": e.get("url"), "req": e.get("req", "")}
                       for e in r["http"] if isinstance(e, dict)]
        else:
            checked = [{"method": c.get("method"), "url": scrub_url(c.get("url")), "req": scrub(c.get("req", ""))}
                       for c in calls]
        if checked:
            r["checks"] = list(checks)
            contract_lines = contract_check(r, draft, checked, wd, opt(a, "--schema"), opt(a, "--fe"))
    # After the contract check: its failed checks carry no `ac`, so they fail every AC the step covers.
    checks = r["checks"]
    r["method"] = draft.get("method") or ("asserted" if checks else "observed")
    covered = step.get("ac") or []
    if len(covered) > 1 and any(c.get("ac") for c in checks):
        acs = {}
        for c in checks:
            for ac in [c.get("ac")] if c.get("ac") else covered:
                if ac in covered:
                    acs[ac] = "fail" if (acs.get(ac) == "fail" or not c.get("ok")) else "pass"
        items = list(r.items())
        at = [k for k, _ in items].index("method") + 1
        r = dict(items[:at] + [("acs", acs)] + items[at:])
    if layer == "sql":
        tables = r.get("tables") or []
        sql = [t for t in tables if str(t.get("source", "")).startswith("SQL:")]
        if sql and not any(t.get("key") for t in tables):
            sql[0]["key"] = True

    out = wd / "results" / "steps" / f"{sid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{sid} [{layer}]: {r['status']} ({len(r['checks'])} checks, {len(shots)} shots, {len(r.get('http') or [])} calls"
          + (", clip" if "video" in r else "") + (f", acs {r['acs']}" if "acs" in r else "")
          + (f", request {r['backend']['request']}, setup {r['backend']['setup']}" if "backend" in r else "") + ")")
    for line in contract_lines + backend_lines:
        print(line)
    if r["status"] in ("fail", "blocked", "manual") and not (r.get("summary") or r.get("failure")):
        print(f"  needs: summary in results/drafts/{sid}.json")
    if layer == "sql" and not any(str(t.get("source", "")).startswith("SQL:") for t in r.get("tables") or []):
        print(f"  needs: tables: put the rows read with verify-backend's api.py sql into results/drafts/{sid}.json "
              f"as a tables entry with source \"SQL: …\"")
    if layer == "api" and not r.get("http"):
        print(f"  needs: http: no API call was recorded. Save the calls from the helper as raw calls or list them as "
              f"`calls` in results/drafts/{sid}.json")
    if layer == "ui" and r["status"] in ("pass", "fail") and not r.get("actions"):
        print(f"  needs: actions: no action was recorded. Install the helper before the step (it logs clicks, typing and "
              f"choices) or list them in results/drafts/{sid}.json; the reader has to see what was done, not only the result")
    if r["status"] == "fail" and not r.get("cause"):
        print(f"  needs: cause (product, known, run, env) in results/drafts/{sid}.json")
    if step.get("known") and r["status"] == "fail" and r.get("cause") != "known":
        print(f"  note: the step is marked as a known failure ({step['known']}); use cause 'known' if this is it")


if __name__ == "__main__":
    main()
