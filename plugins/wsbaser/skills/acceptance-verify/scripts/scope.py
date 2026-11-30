#!/usr/bin/env python3
"""Decide which steps a verify run executes, and record the scope in the work folder.

  scope.py <workdir> --env <local|url+tenant> --run-id <id> [--layer api|ui] [--step <id>[,<id>…]] [--family <module:family>]
  scope.py <workdir> --resume [--layer ...] [--env ...]

--layer api runs `api` and `sql` steps; --layer ui runs `ui` steps. It needs a `layer` on every step.
An out-of-layer step that already has a result on the page (run-data.json results.steps) keeps it and
the run is `partial`; one without a result gets a `skip` step file ("layer not in scope").
--step takes one step id or a comma list (`3.2,3.4`); every id must exist and be in the layer. Those steps
run in page order, the run is `partial`, and run.json `scope.step` records the list as given.
--env is `local`, or `<url>+<tenant>` split at the last `+`; the URL must be http(s) and carry a
dev/test marker, and no login, query string or fragment (those are refused). Only target, app and tenant reach run.json, never credentials.

--resume reuses the work folder and run id from results/run.json, with its recorded --layer and --env
(a different value is an error). A step is done when results/steps/<id>.json exists (a skip file counts);
a raw file without a step file does not count, so that step runs again. The run continues with the
in-scope steps that are not done; the first one's phase is "resume from phase N". --step, --run-id and
--family cannot be combined with --resume. A `partial: true` already in run.json is kept. When nothing is
left to run, `inProgress` is not set again.

Everything is checked before anything is written. Errors print `error: ...` to stdout and exit 1.
"""
import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

LAYER_SCOPE = {"api": {"api", "sql"}, "ui": {"ui"}}
MARKERS = ("dev", "test", "staging", "uat", "localhost", "127.0.0.1")
SKIP_SUMMARY = "layer not in scope"


class ScopeError(ValueError):
    pass


@dataclass
class Plan:
    run: list = field(default_factory=list)
    skip: list = field(default_factory=list)
    keep: list = field(default_factory=list)
    resume_phase: "int | None" = None
    values: dict = field(default_factory=dict)
    partial: bool = False


def parse_env(text):
    text = (text or "").strip()
    if text == "local":
        return {"target": "local"}
    url, sep, tenant = text.rpartition("+")
    if not sep or not tenant.strip():
        raise ScopeError(f"--env is `local` or `<url>+<tenant>`; got {text!r} (a deployed run needs a tenant)")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ScopeError(f"--env url must be http(s); got {url!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ScopeError("--env url must not carry a login (user:pass@); pass the login separately, it never goes into run.json")
    if parsed.query or parsed.fragment or "?" in url or "#" in url:
        raise ScopeError("--env url must not carry a query string or fragment; give the plain app address")
    if not any(m in parsed.hostname.lower() for m in MARKERS):
        raise ScopeError(f"{url} has no dev/test marker ({', '.join(MARKERS)}); deployed runs go only against dev/test")
    return {"target": "deployed", "app": url, "tenant": tenant.strip()}


def _earlier_results(data):
    steps = (data.get("results") or {}).get("steps") or {}
    if isinstance(steps, dict):
        return set(steps)
    return {s.get("id") for s in steps if isinstance(s, dict)}


def step_ids(step):
    """--step as a list of ids: a single id, a comma list `a,b`, or a list."""
    if not step:
        return []
    parts = step.split(",") if isinstance(step, str) else list(step)
    return [p.strip() for p in parts if p and p.strip()]


def plan(data, done, *, layer=None, step=None, resume=False):
    steps = data.get("steps") or []
    ids = [s["id"] for s in steps]
    wanted_ids = step_ids(step)
    if resume and wanted_ids:
        raise ScopeError("--step cannot be combined with --resume")
    for sid in wanted_ids:
        if sid not in ids:
            raise ScopeError(f"no step {sid} in run-data.json")
    if layer:
        if layer not in LAYER_SCOPE:
            raise ScopeError(f"--layer is api or ui; got {layer!r}")
        bare = [s["id"] for s in steps if not s.get("layer")]
        if bare:
            raise ScopeError(f"--layer needs a layer on every step; no layer on step {', '.join(bare)}")
    by_id = {s["id"]: s for s in steps}
    in_layer = (lambda s: s.get("layer") in LAYER_SCOPE[layer]) if layer else (lambda s: True)
    for sid in wanted_ids:
        if not in_layer(by_id[sid]):
            raise ScopeError(f"step {sid} is not in layer {layer}")

    have = _earlier_results(data)
    p = Plan(partial=bool(wanted_ids))
    for s in steps:
        sid = s["id"]
        wanted = sid in wanted_ids if wanted_ids else in_layer(s)
        if wanted:
            if not (resume and sid in done):
                p.run.append(sid)
        elif not wanted_ids and sid not in done:
            # out of layer: keep an earlier result, else record a skip
            (p.keep if sid in have else p.skip).append(sid)
        elif wanted_ids and sid in have:
            p.keep.append(sid)
    if p.keep and layer:
        p.partial = True
    if resume:
        for s in steps:
            if s["id"] in done:
                p.values.update(done[s["id"]].get("values") or {})
        if p.run:
            p.resume_phase = by_id[p.run[0]].get("ph")
    return p


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ScopeError(f"cannot read {path}: {e}")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"error: {message}")
        sys.exit(1)


def _same_env(recorded, wanted):
    return all(recorded.get(k) == wanted.get(k) for k in ("target", "app", "tenant"))


def main(argv):
    ap = _Parser(description=__doc__.split("\n")[0])
    ap.add_argument("workdir")
    ap.add_argument("--env")
    ap.add_argument("--run-id")
    ap.add_argument("--layer", choices=sorted(LAYER_SCOPE))
    ap.add_argument("--step")
    ap.add_argument("--family")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args(argv)

    wd = Path(a.workdir)
    if not (wd / "run-data.json").is_file():
        raise ScopeError(f"no run-data.json in {wd}; run extract.py first")
    data = _read_json(wd / "run-data.json")
    run_p = wd / "results" / "run.json"
    steps_dir = wd / "results" / "steps"
    run = _read_json(run_p) if run_p.is_file() else {}
    done = {p.stem: _read_json(p) for p in sorted(steps_dir.glob("*.json"))} if steps_dir.is_dir() else {}

    if a.resume:
        for flag, value in (("--step", a.step), ("--run-id", a.run_id), ("--family", a.family)):
            if value is not None:
                raise ScopeError(f"{flag} cannot be combined with --resume")
        if not run.get("id") or not isinstance(run.get("scope"), dict):
            raise ScopeError("nothing to resume: no results/run.json with a run id and scope")
        sc = run["scope"]
        if a.layer and a.layer != sc.get("layer"):
            raise ScopeError(f"--resume keeps the recorded layer {sc.get('layer') or 'none'}; got --layer {a.layer}")
        env = run.get("env") or {}
        if a.env and not _same_env(env, parse_env(a.env)):
            raise ScopeError(f"--resume keeps the recorded env {env.get('target')}; got a different --env")
        if not env.get("target"):
            raise ScopeError("nothing to resume: run.json has no env")
        run_id, layer, step, family = run["id"], sc.get("layer"), sc.get("step"), sc.get("family")
        p = plan(data, done, layer=layer, step=step, resume=False) if step else plan(data, done, layer=layer, resume=True)
        if step:
            p.run = [s for s in p.run if s not in done]
            if p.run:
                p.resume_phase = next(s.get("ph") for s in data["steps"] if s["id"] == p.run[0])
            p.values = {}
            for s in data["steps"]:
                p.values.update((done.get(s["id"]) or {}).get("values") or {})
        env_new = None
    else:
        if not a.env or not a.run_id:
            raise ScopeError("a new run needs --env and --run-id")
        env_new = parse_env(a.env)
        if any(steps_dir.glob("*.json")) if steps_dir.is_dir() else False:
            raise ScopeError(f"{steps_dir} already holds step files; start from a fresh work folder (extract.py), or use --resume")
        run_id, layer, step = a.run_id, a.layer, a.step
        family = a.family or (data.get("meta") or {}).get("family") or None
        p = plan(data, done, layer=layer, step=step)

    # all checks passed: write
    steps_dir.mkdir(parents=True, exist_ok=True)
    by_id = {s["id"]: s for s in data["steps"]}
    for sid in p.skip:
        out = {"id": sid, "status": "skip", "layer": by_id[sid].get("layer"), "summary": SKIP_SUMMARY}
        (steps_dir / f"{sid}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    run["id"] = run_id
    if env_new is not None:
        env = dict(run.get("env") or {})
        for k in ("app", "tenant"):
            env.pop(k, None)
        env.update(env_new)
        run["env"] = env
    run["scope"] = {"layer": layer, "step": step, "family": family, "resume": a.resume}
    if p.partial or (a.resume and run.get("partial")):
        run["partial"] = True
    else:
        run.pop("partial", None)
    finished = a.resume and not p.run
    if not finished:
        run["inProgress"] = True
    run_p.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")

    print(f"run {run_id}")
    print(f"steps: {', '.join(p.run) if p.run else '(none)'}")
    if p.skip:
        print(f"skip (layer not in scope): {', '.join(p.skip)}")
    if p.keep:
        print(f"kept from the earlier run: {', '.join(p.keep)}")
    if a.resume and p.resume_phase is not None:
        print(f"resume from phase {p.resume_phase}")
    if finished:
        print("nothing left to run: every in-scope step has a step file")
    if p.values:
        print(f"values: {json.dumps(p.values, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ScopeError as e:
        print(f"error: {e}")
        sys.exit(1)
