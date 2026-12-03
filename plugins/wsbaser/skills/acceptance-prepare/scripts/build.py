#!/usr/bin/env python3
"""Build an acceptance-prepare page from a run-data JSON file.

Usage: python build.py <run-data.json> <out.html>

Checks the data before building, so a broken reference shows up here
instead of as a silently empty step in the page. Exits non-zero on errors.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_checks  # noqa: E402
import seed  # noqa: E402
import why  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"
APP_JS = TEMPLATE.with_name("template.js.txt")
TOKEN = re.compile(r"\{([A-Z][A-Z0-9_]*)\}")
RESERVED = {"BASE", "ALIAS"}


def strings(node):
    """Yield every string inside a JSON value."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def validate(d, out_dir=None, published=(), base_dir=None):
    errors, warnings = [], []
    for k in ("meta", "phases", "steps"):
        if k not in d:
            errors.append(f"missing top-level key '{k}'")
    if errors:
        return errors, warnings
    for k in ("ticket", "title", "storageKey"):
        if not d["meta"].get(k):
            errors.append(f"meta.{k} is required")

    fields = {}
    for g in (d.get("data") or {}).get("groups", []):
        for f in g.get("fields", []):
            if f["k"] in fields:
                errors.append(f"field '{f['k']}' defined twice")
            fields[f["k"]] = f
        for r in (g.get("table") or {}).get("rows", []):
            for c in r.get("cells", []):
                if isinstance(c, dict) and c.get("k") and c["k"] not in fields:
                    errors.append(f"table cell in group '{g['title']}' uses undefined field '{c['k']}'")

    ids = [s.get("id") for s in d["steps"]]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        errors.append(f"duplicate step ids: {sorted(dupes)}")
    key_steps = {r["step"] for r in (d.get("key") or {}).get("rows", [])}
    for s in d["steps"]:
        for req in ("id", "t", "d", "e"):
            if not s.get(req):
                errors.append(f"step {s.get('id')}: '{req}' is required")
        if not isinstance(s.get("ph"), int) or not 0 <= s["ph"] < len(d["phases"]):
            errors.append(f"step {s.get('id')}: phase index {s.get('ph')} out of range")
        for k in s.get("fields", []):
            if k not in fields:
                errors.append(f"step {s['id']}: inline field '{k}' is not defined in data.groups")
        if s.get("check") and s["check"] not in key_steps:
            errors.append(f"step {s['id']}: check '{s['check']}' has no row in key.rows")
        if not s.get("b"):
            warnings.append(f"step {s['id']}: no business meaning (b)")
        if s.get("assume") is not None and not (isinstance(s["assume"], list) and all(isinstance(x, str) for x in s["assume"])):
            errors.append(f"step {s['id']}: 'assume' must be a list of strings")
        for a in s.get("ac") or []:
            if d.get("ac") and a not in d["ac"]:
                errors.append(f"step {s['id']}: ac '{a}' is not in ac")

    for check in (family_checks.check_scope, family_checks.check_layers, family_checks.check_oracles, family_checks.check_expect):
        e, w = check(d)
        errors.extend(e)
        warnings.extend(w)

    col_ac = (d.get("key") or {}).get("colAc")
    if col_ac is not None:
        if len(col_ac) != len((d.get("key") or {}).get("cols", [])):
            errors.append("key.colAc must have one AC per column in key.cols")
        for a in col_ac:
            if a and a not in (d.get("ac") or {}):
                errors.append(f"key.colAc names '{a}', which is not in ac")
    elif (d.get("key") or {}).get("rows") and len(d.get("ac") or {}) > 1:
        warnings.append("key.colAc missing: a failed answer-sheet column will fail every AC its step covers")

    for r in (d.get("key") or {}).get("rows", []):
        if r["step"] not in ids:
            errors.append(f"key row '{r['step']}' points to a step that does not exist")
        cols = (d.get("key") or {}).get("cols", [])
        if len(r.get("items", [])) != len(cols):
            errors.append(f"key row '{r['step']}' has {len(r.get('items', []))} items for {len(cols)} columns")
        for c in r.get("items", []):
            if c.get("v") and c["v"] not in fields:
                errors.append(f"key row '{r['step']}' references undefined field '{c['v']}'")

    dom = d.get("domain")
    if not dom:
        errors.append("domain is required: the 'Why it exists' tab")
    else:
        figs = dom.get("figures") or []
        if not any("<svg" in (f.get("html") or "") for f in figs):
            errors.append("domain.figures needs at least one figure with an inline <svg> picture")
        for f in figs:
            if "{" in (f.get("html") or "") and TOKEN.search(f["html"]):
                errors.append(f"domain figure '{f.get('h')}': use <tspan data-t=\"KEY\"> for live values, not {{KEY}} inside SVG")

    covered = set()
    for ac, (_, refs) in (d.get("ac") or {}).items():
        for i in refs:
            if i not in ids:
                errors.append(f"{ac} lists step '{i}' that does not exist")
            covered.add(i)
        if not refs:
            errors.append(f"{ac} has no covering step")
    if not d.get("ac"):
        warnings.append("no acceptance criteria mapped (ac)")

    for text in strings({k: v for k, v in d.items() if k not in ("data", "results")}):
        for name in TOKEN.findall(text):
            if name not in fields and name not in RESERVED:
                warnings.append(f"token {{{name}}} has no field; it will render literally")

    if d.get("results"):
        emails = {m for t in strings(d["results"]) for m in re.findall(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", t)}
        if emails:
            warnings.append(f"results contain email addresses {sorted(emails)[:3]}; replace them with [email] unless the step is about them")
        validate_results(d["results"], ids, fields, out_dir, set(published), errors, warnings, d["steps"])
    for text in strings(d):
        for pat, what in SECRETS:
            if pat.search(text):
                errors.append(f"looks like a {what} in the run data; redact it (the page is shareable): {pat.search(text).group(0)[:24]}…")
    errors.extend(check_seed(d, base_dir))
    return errors, sorted(set(warnings))


def seed_log_path(base_dir):
    return Path(base_dir) / seed.LOG_NAME


def embedded_seed_log(d, base_dir):
    """The how.seedLog of a page that was already built (run data extracted from a published page),
    when there is no local script and log to check instead. None otherwise."""
    log = (d.get("how") or {}).get("seedLog") if isinstance(d.get("how"), dict) else None
    if not isinstance(log, dict):
        return None
    if base_dir is not None:
        cfg = d["data"]["seed"]
        try:
            local = seed.resolve_script(base_dir, cfg.get("script")).is_file() or seed_log_path(base_dir).is_file()
        except ValueError:
            local = False
        if local:
            return None
    return log


def check_embedded_seed_log(d):
    """The script is not here to compare against, but the log must still be a passing one and hold no secrets."""
    text = d["how"]["seedLog"].get("text")
    if not isinstance(text, str):
        return ["how.seedLog.text must be the seed dry-run log"]
    errors = seed.check_log_structure(text)
    for pat, what in SECRETS:
        m = pat.search(text)
        if m:
            errors.append(f"looks like a {what} in the embedded seed log (how.seedLog); rebuild the page from a clean dry run: {m.group(0)[:24]}…")
    return errors


def check_seed(d, base_dir):
    """data.seed needs a passing, current dry-run log next to the run data, or (on run data taken
    from a published page) a passing embedded how.seedLog. Returns errors."""
    cfg = (d.get("data") or {}).get("seed") if isinstance(d.get("data"), dict) else None
    if cfg is None:
        return []
    if not isinstance(cfg, dict):
        return ["data.seed must be an object"]
    if embedded_seed_log(d, base_dir) is not None:
        return check_embedded_seed_log(d)
    if base_dir is None:
        return ["data.seed needs the run-data file's location"]
    try:
        script = seed.resolve_script(base_dir, cfg.get("script"))
    except ValueError as e:
        return [str(e)]
    if not script.is_file():
        return [f"data.seed.script '{cfg['script']}' not found"]
    log = seed_log_path(base_dir)
    if not log.is_file():
        return [f"data.seed has no {seed.LOG_NAME} next to run-data.json; run scripts/seed.py <workdir> --env <url|local> --dry-run"]
    text = log.read_text(encoding="utf-8", errors="replace")
    errors = seed.check_log(text, script)
    for pat, what in SECRETS:
        m = pat.search(text)
        if m:
            errors.append(f"looks like a {what} in {seed.LOG_NAME}; the seed script prints it, so stop it printing that and run the dry run again: {m.group(0)[:24]}…")
    return errors


STATUSES = {"pass", "fail", "blocked", "skip", "manual"}
METHODS = {"asserted", "observed", "manual"}
CAUSES = {"product", "run", "env", "known"}
SECRETS = [
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_.=]{16,}"), "bearer token"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"), "JWT"),
    (re.compile(r"(?i)\"(password|passwd|secret|refresh_?token|access_?token|client_?secret)\"\s*:\s*\"(?!\[redacted\])[^\"]+\""), "credential field"),
    # A placeholder such as "Bearer {TOKEN}" or "<token>" is fine; a real value is not.
    (re.compile(r"(?i)(?:^|\n)\s*(?:authorization|cookie|set-cookie)\s*:\s*(?!\[redacted\])(?:bearer\s+|basic\s+)?(?![{<\[])\S{8,}"), "auth header"),
]


def validate_results(res, ids, fields, out_dir, published, errors, warnings, steps_all=()):
    """Automated results: every reference must resolve, and every file the page shows must exist."""
    run = res.get("run") or {}
    if not run.get("id"):
        errors.append("results.run.id is required (a new id makes the page drop marks made against an older run)")
    videos = {v.get("id"): v for v in res.get("videos", [])}

    def need_file(src, where):
        if not src:
            errors.append(f"{where}: empty file path")
        elif out_dir and src not in published and not (out_dir / src).is_file():
            errors.append(f"{where}: file '{src}' not found next to the page")

    for v in videos.values():
        need_file(v.get("src"), f"video {v.get('id')}")
    for k in (res.get("values") or {}):
        if k not in fields:
            errors.append(f"results.values.{k} is not a field in data.groups")
    # A workaround without a kind is treated as a mock, so an undeclared stub cannot pass as the real backend.
    mock_names = {w.get("name") for w in run.get("workarounds") or []
                  if isinstance(w, dict) and w.get("kind") != "patch"}
    for w in run.get("workarounds") or []:
        if not isinstance(w, dict):
            continue
        if w.get("kind") is None:
            warnings.append(f"results.run.workarounds '{w.get('name')}': no kind; treated as mock. Set kind mock "
                            f"(answers in place of the server) or patch (changes the request; the server still answers)")
        elif w["kind"] not in ("mock", "patch"):
            errors.append(f"results.run.workarounds '{w.get('name')}': kind must be mock (answers in place of "
                          f"the server) or patch (changes the request; the server still answers)")
    for sid, r in (res.get("steps") or {}).items():
        where = f"results step {sid}"
        if sid not in ids:
            errors.append(f"{where}: no such step")
        st = r.get("status")
        if st not in STATUSES:
            errors.append(f"{where}: status '{st}' is not one of {sorted(STATUSES)}")
        if r.get("method") and r["method"] not in METHODS:
            errors.append(f"{where}: method '{r['method']}' is not one of {sorted(METHODS)}")
        if r.get("cause") and r["cause"] not in CAUSES:
            errors.append(f"{where}: cause '{r['cause']}' is not one of {sorted(CAUSES)}")
        if st in ("fail", "blocked", "manual") and not (r.get("summary") or r.get("failure")):
            errors.append(f"{where}: a {st} step needs a summary or failure that says why")
        step_def = next((s for s in steps_all if s.get("id") == sid), {})
        if st == "blocked":
            need = r.get("needs")
            needed = (res.get("steps") or {}).get(need) if need else None
            if not need:
                errors.append(f"{where}: blocked needs 'needs' = the earlier step whose failure makes it impossible; otherwise do the step")
            elif not needed or needed.get("status") not in ("fail", "blocked"):
                errors.append(f"{where}: blocked on '{need}', which did not fail; do the step")
        if st == "manual" and not step_def.get("human"):
            errors.append(f"{where}: manual is only for a step the page marks 'human'; do the step yourself")
        if st == "fail" and not r.get("cause"):
            errors.append(f"{where}: a failed step needs a cause (product, run, env or known)")
        for a, v in (r.get("acs") or {}).items():
            step = next((s for s in steps_all if s.get("id") == sid), {})
            if a not in (step.get("ac") or []):
                errors.append(f"{where}: acs names '{a}', which the step does not cover")
            if v not in ("pass", "fail", "skip"):
                errors.append(f"{where}: acs.{a} must be pass, fail or skip")
        rc, fx = (r.get("failure") or {}).get("rootCause"), (r.get("failure") or {}).get("fix")
        if rc is not None:
            if not (rc.get("summary") or "").strip():
                errors.append(f"{where}: rootCause needs a summary naming the defect and why it happens")
            if rc.get("confidence") not in ("high", "medium", "low"):
                errors.append(f"{where}: rootCause.confidence must be high, medium or low")
            if not (rc.get("proof") or "").strip():
                errors.append(f"{where}: rootCause needs 'proof': how it was confirmed, or 'code reading only'")
            if rc.get("where") is not None and not isinstance(rc["where"], list):
                errors.append(f"{where}: rootCause.where must be a list of file:line")
        if fx is not None:
            if not (fx.get("summary") or "").strip() and not (fx.get("notProposed") or "").strip():
                errors.append(f"{where}: fix needs a summary, or notProposed saying why there is none")
            opts = [o.get("id") for o in fx.get("options") or []]
            if opts and fx.get("chosen") not in opts:
                errors.append(f"{where}: fix.chosen '{fx.get('chosen')}' is not one of the fix options {opts}")
            if fx.get("needsOwner") and not (fx.get("needsOwnerReason") or "").strip():
                errors.append(f"{where}: fix.needsOwner needs needsOwnerReason")
        validate_backend(r, where, st, mock_names, errors, warnings)
        if r.get("issue") is not None and not isinstance(r["issue"], str):
            errors.append(f"{where}: issue must be a short string shared by steps that fail for the same reason")
        checks = r.get("checks") or []
        if r.get("method") == "asserted" and not checks:
            errors.append(f"{where}: method 'asserted' needs at least one check with expected and actual")
        for c in checks:
            if "ok" not in c or "actual" not in c:
                errors.append(f"{where}: every check needs 'actual' and 'ok'")
            if c.get("pageSaid") is not None and not (c.get("why") or "").strip():
                errors.append(f"{where}: check '{c.get('what')}' corrects the page's expectation without 'why'")
        if st == "pass" and any(not c.get("ok") for c in checks):
            errors.append(f"{where}: passes although a check does not hold")
        key_table = any(isinstance(t, dict) and t.get("key") for t in r.get("tables") or [])
        if st in ("pass", "fail") and not r.get("shots") and not r.get("http") and not key_table:
            warnings.append(f"{where}: {st} without a screenshot, API call or key table; the viewer has nothing to look at")
        for i, sh in enumerate(r.get("shots") or []):
            need_file(sh.get("src"), f"{where} shot {i + 1}")
        for h in r.get("http") or []:
            if h.get("full"):
                need_file(h["full"], f"{where} http {h.get('url')}")
        vref = r.get("video")
        if vref and vref.get("src"):
            need_file(vref["src"], f"{where} recording")
            if not vref.get("dur"):
                errors.append(f"{where}: a step recording needs 'dur' in seconds (measure it in a browser)")
        elif vref:
            if vref.get("id") not in videos:
                errors.append(f"{where}: video '{vref.get('id')}' is not in results.videos")
            elif not (0 <= vref.get("t0", -1) <= vref.get("t1", -1)):
                errors.append(f"{where}: video t0/t1 must satisfy 0 <= t0 <= t1")
    validate_run_extras(res, ids, errors)
    missing = [i for i in ids if i not in (res.get("steps") or {})]
    if missing and not run.get("inProgress"):
        warnings.append(f"no automated result for steps {missing}; they show as 'not part of the automated run'")


GRADES = ("valid", "weak", "invalid")
FINDING_KEYS = ("id", "issue", "severity", "steps", "violates", "expected", "actual", "repro", "evidence",
                "where", "families", "rootCause", "bugDraft")
FINDING_SEVERITIES = ("wrong money", "wrong state", "wrong message", "cosmetic")


BACKEND_PARTS = ("request", "setup")  # each "real" or "mocked"


def validate_backend(r, where, st, mock_names, errors, warnings):
    """Every pass or fail says whether the real backend answered its checked request and its set-up."""
    b = r.get("backend")
    mocked_by = sorted(set(r.get("workarounds") or []) & mock_names)
    if b is None:
        if st in ("pass", "fail"):
            (errors if mocked_by else warnings).append(
                f"{where}: no backend record" + (f", although mock workarounds {mocked_by} touched it" if mocked_by else "")
                + "; the page shows 'Backend not recorded'. Set backend.request and backend.setup (real or mocked)")
        return
    if not isinstance(b, dict) or any(b.get(p) not in ("real", "mocked") for p in BACKEND_PARTS):
        errors.append(f"{where}: backend needs request and setup, each real or mocked")
        return
    mocked = [p for p in BACKEND_PARTS if b[p] == "mocked"]
    if not mocked and mocked_by:
        errors.append(f"{where}: backend request and setup are real, but mock workarounds {mocked_by} answered for it")
    if mocked and not (b.get("why") or "").strip():
        errors.append(f"{where}: backend has a mocked part, so it needs 'why': why the real backend could not be used")
    mocks = b.get("mocks") or {}
    for p in mocked:
        calls = mocks.get(p) if isinstance(mocks, dict) else None
        if not calls or not isinstance(calls, list) or not all(isinstance(c, str) and c.strip() for c in calls):
            errors.append(f"{where}: backend.{p} is mocked, so it needs mocks.{p}: the mocked calls and what they answered")


def validate_run_extras(res, ids, errors):
    """results.findings, run.audit, each step's audit grade and run.newlyFailing / newlyPassing."""
    run = res.get("run") or {}
    audit = run.get("audit")
    if audit is not None:
        for k in GRADES:
            if not isinstance(audit.get(k), int) or isinstance(audit.get(k), bool):
                errors.append(f"results.run.audit.{k} must be an integer count")
    for sid, r in (res.get("steps") or {}).items():
        grade = (r.get("audit") or {}).get("grade") if r.get("audit") is not None else None
        if r.get("audit") is not None and grade not in GRADES:
            errors.append(f"results step {sid}: audit.grade '{grade}' is not one of {list(GRADES)}")
    for k in ("newlyFailing", "newlyPassing"):
        v = run.get(k)
        if v is None:
            continue
        if not isinstance(v, list):
            errors.append(f"results.run.{k} must be a list of step ids")
            continue
        for sid in v:
            if sid not in ids:
                errors.append(f"results.run.{k} names step '{sid}' that does not exist")
    found = res.get("findings")
    if found is None:
        return
    if not isinstance(found, list):
        errors.append("results.findings must be a list")
        return
    for i, f in enumerate(found):
        where = f"results finding {i + 1}" + (f" ({f.get('id')})" if isinstance(f, dict) and f.get("id") else "")
        if not isinstance(f, dict):
            errors.append(f"{where}: must be an object")
            continue
        for k in FINDING_KEYS:
            if k not in f:
                errors.append(f"{where}: missing key '{k}'")
        if "severity" in f and f["severity"] not in FINDING_SEVERITIES:
            errors.append(f"{where}: severity '{f['severity']}' is not one of {list(FINDING_SEVERITIES)}")
        if "steps" in f:
            if not isinstance(f["steps"], list):
                errors.append(f"{where}: steps must be a list of step ids")
            else:
                for sid in f["steps"]:
                    if sid not in ids:
                        errors.append(f"{where}: step '{sid}' does not exist")
        if "bugDraft" in f:
            summary = (f["bugDraft"] or {}).get("summary") if isinstance(f["bugDraft"], dict) else None
            if not isinstance(summary, str) or not summary.startswith("Bug:"):
                errors.append(f"{where}: bugDraft.summary must start with 'Bug:'")


def resolve_domain(d, base_dir):
    """Replace domain {"file": ...} with the object read from that why.md. Returns errors."""
    dom = d.get("domain")
    if not isinstance(dom, dict) or "file" not in dom:
        return []
    ref = dom["file"]
    if not isinstance(ref, str) or not ref:
        return ["domain.file must be a path string"]
    if base_dir is None:
        return ["domain.file needs the run-data file's location"]
    path = Path(ref)
    if not path.is_absolute():
        path = Path(base_dir) / path
    try:
        d["domain"] = why.load_domain(path)
    except why.WhyError as e:
        return [f"domain.file: {e}"]
    return []


def build(data, out_path, published=(), base_dir=None):
    """Validate and write the page. Returns False (after printing errors) when the data is broken."""
    out_path = Path(out_path)
    domain_errors = resolve_domain(data, base_dir)
    if domain_errors:
        for e in domain_errors:
            print(f"error: {e}")
        return False
    errors, warnings = validate(data, out_path.resolve().parent, published, base_dir=base_dir)
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        for e in errors:
            print(f"error: {e}")
        return False
    page = data
    if isinstance((data.get("data") or {}).get("seed"), dict) and embedded_seed_log(data, base_dir) is None:
        # The log goes into the page only; the caller's run data stays as written.
        page = dict(data)
        page["how"] = dict(data.get("how") or {})
        page["how"]["seedLog"] = {"script": data["data"]["seed"]["script"],
                                  "text": seed_log_path(base_dir).read_text(encoding="utf-8", errors="replace")}
    payload = json.dumps(page, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__TITLE__", f"{data['meta']['ticket']} Acceptance Run")
    # The page script lives in a .txt file so code formatters leave it alone.
    html = html.replace("/*__APP_JS__*/", APP_JS.read_text(encoding="utf-8"))
    html = html.replace("/*__RUN_DATA__*/", payload)
    out_path.write_text(html, encoding="utf-8", newline="\n")
    print(f"built {out_path} ({len(data['steps'])} steps, {len(data.get('ac') or {})} ACs"
          + (f", results for {len((data.get('results') or {}).get('steps') or {})} steps" if data.get("results") else "") + ")")
    return True


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src = Path(sys.argv[1]).resolve()
    data = json.loads(src.read_text(encoding="utf-8"))
    if not build(data, sys.argv[2], base_dir=src.parent):
        sys.exit(1)


if __name__ == "__main__":
    main()
