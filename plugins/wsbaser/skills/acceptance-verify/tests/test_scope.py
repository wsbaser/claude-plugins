import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script
import scope
from scope import ScopeError, parse_env, plan

DATA = json.loads((FIXTURES / "three-layer" / "run-data.json").read_text(encoding="utf-8"))


def fresh(with_results=False):
    d = copy.deepcopy(DATA)
    if with_results:
        d["results"] = {"steps": [{"id": "1.1", "status": "pass"}, {"id": "1.2", "status": "pass"}]}
    return d


def result(sid, values=None):
    r = {"id": sid, "status": "pass"}
    if values:
        r["values"] = values
    return r


class Scope(unittest.TestCase):
    def setUp(self):
        self.wd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.wd, True)
        shutil.copy(FIXTURES / "three-layer" / "run-data.json", self.wd / "run-data.json")

    def cli(self, *args):
        return run_script("scope.py", self.wd, *args)

    def steps_dir(self):
        return self.wd / "results" / "steps"

    def run_json(self):
        return json.loads((self.wd / "results" / "run.json").read_text(encoding="utf-8"))

    # --- plan / parse_env
    def test_layer_api_runs_api_and_sql(self):
        p = plan(fresh(), {}, layer="api")
        self.assertEqual(p.run, ["1.1", "1.2"])
        self.assertEqual(p.skip, ["2.1"])
        self.assertIs(p.partial, False)

    def test_layer_ui_keeps_earlier_results(self):
        p = plan(fresh(True), {}, layer="ui")
        self.assertEqual(p.run, ["2.1"])
        self.assertEqual(p.skip, [])
        self.assertEqual(p.keep, ["1.1", "1.2"])
        self.assertIs(p.partial, True)

    def test_layer_on_page_without_layers_is_error(self):
        d = fresh()
        for s in d["steps"]:
            del s["layer"]
        with self.assertRaises(ScopeError) as c:
            plan(d, {}, layer="api")
        self.assertIn("layer", str(c.exception))
        data = json.loads((self.wd / "run-data.json").read_text(encoding="utf-8"))
        for s in data["steps"]:
            del s["layer"]
        (self.wd / "run-data.json").write_text(json.dumps(data), encoding="utf-8")
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 1)
        self.assertIn("error:", out)
        self.assertFalse(self.steps_dir().exists() and list(self.steps_dir().iterdir()))
        self.assertFalse((self.wd / "results" / "run.json").exists())

    def test_no_layer_runs_all(self):
        self.assertEqual(plan(fresh(), {}).run, ["1.1", "1.2", "2.1"])

    def test_step_partial(self):
        p = plan(fresh(), {}, step="1.2")
        self.assertEqual(p.run, ["1.2"])
        self.assertIs(p.partial, True)
        with self.assertRaises(ScopeError) as c:
            plan(fresh(), {}, step="9.9")
        self.assertIn("no step 9.9", str(c.exception))
        with self.assertRaises(ScopeError) as c:
            plan(fresh(), {}, step="2.1", layer="api")
        self.assertIn("not in layer", str(c.exception))

    def test_step_list(self):
        for step in ("1.2,1.1", ["1.2", "1.1"], " 1.1 , 1.2 "):
            p = plan(fresh(), {}, step=step)
            self.assertEqual(p.run, ["1.1", "1.2"], step)
            self.assertIs(p.partial, True)
        p = plan(fresh(True), {}, step="1.1,2.1")
        self.assertEqual(p.run, ["1.1", "2.1"])
        self.assertEqual(p.keep, ["1.2"])
        with self.assertRaises(ScopeError) as c:
            plan(fresh(), {}, step="1.1,9.9")
        self.assertIn("no step 9.9", str(c.exception))
        with self.assertRaises(ScopeError) as c:
            plan(fresh(), {}, step="1.1,2.1", layer="api")
        self.assertIn("step 2.1 is not in layer api", str(c.exception))
        self.assertEqual(plan(fresh(), {}, step="1.2", layer="api").run, ["1.2"])

    def test_resume_skips_steps_with_results(self):
        done = {"1.1": result("1.1", {"A": "1"}), "1.2": result("1.2")}
        p = plan(fresh(), done, resume=True)
        self.assertEqual(p.run, ["2.1"])
        self.assertEqual(p.resume_phase, 1)
        self.assertEqual(p.values, {"A": "1"})

    def test_resume_reruns_step_with_raw_only(self):
        p = plan(fresh(), {"1.1": result("1.1")}, resume=True)
        self.assertEqual(p.run, ["1.2", "2.1"])
        self.assertEqual(p.resume_phase, 0)

    def test_resume_counts_skip_files(self):
        done = {"1.1": result("1.1"), "1.2": result("1.2"),
                "2.1": {"id": "2.1", "status": "skip", "layer": "ui", "summary": "layer not in scope"}}
        p = plan(fresh(), done, layer="api", resume=True)
        self.assertEqual(p.run, [])
        self.assertIsNone(p.resume_phase)

    def test_resume_with_step_is_error(self):
        with self.assertRaises(ScopeError):
            plan(fresh(), {}, step="1.1", resume=True)

    def test_env_local(self):
        self.assertEqual(parse_env("local"), {"target": "local"})

    def test_env_deployed(self):
        self.assertEqual(parse_env("https://dev.my7c.is+martin"),
                         {"target": "deployed", "app": "https://dev.my7c.is", "tenant": "martin"})

    def test_env_production_url_refused(self):
        with self.assertRaises(ScopeError) as c:
            parse_env("https://my7c.is+martin")
        self.assertIn("dev/test marker", str(c.exception))

    def test_env_missing_tenant_refused(self):
        for bad in ("https://dev.my7c.is", "ftp://dev.x+t", ""):
            with self.assertRaises(ScopeError, msg=bad) as c:
                parse_env(bad)
        with self.assertRaises(ScopeError) as c:
            parse_env("https://dev.my7c.is")
        self.assertIn("tenant", str(c.exception))

    def test_env_credentials_refused(self):
        with self.assertRaises(ScopeError) as c:
            parse_env("https://user:secret@dev.my7c.is+martin")
        self.assertIn("login", str(c.exception))
        self.assertNotIn("secret", str(c.exception))
        with self.assertRaises(ScopeError) as c:
            parse_env("https://dev.my7c.is/?token=abc+t")
        self.assertIn("query", str(c.exception))
        with self.assertRaises(ScopeError):
            parse_env("https://dev.my7c.is/#frag+t")

    # --- CLI
    def test_cli_env_with_login_writes_nothing(self):
        for env in ("https://user:secret@dev.my7c.is+t", "https://dev.my7c.is/?token=abc+t"):
            rc, out, err = self.cli("--env", env, "--run-id", "r-1")
            self.assertEqual(rc, 1)
            self.assertNotIn("secret", out)
            res = self.wd / "results"
            self.assertFalse(res.exists() and [p for p in res.rglob("*") if p.is_file()])

    def test_cli_layer_writes_skip_and_run_json(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 0, out + err)
        skip = json.loads((self.steps_dir() / "2.1.json").read_text(encoding="utf-8"))
        self.assertEqual(skip, {"id": "2.1", "status": "skip", "layer": "ui", "summary": "layer not in scope"})
        rj = self.run_json()
        self.assertEqual(rj["id"], "r-1")
        self.assertEqual(rj["env"]["target"], "local")
        self.assertEqual(rj["scope"]["layer"], "api")
        self.assertIs(rj["inProgress"], True)
        self.assertNotIn("partial", rj)
        self.assertIn("run r-1", out)
        self.assertIn("steps: 1.1, 1.2", out)

    def test_cli_preserves_run_json_keys(self):
        (self.wd / "results").mkdir()
        (self.wd / "results" / "run.json").write_text(json.dumps({"by": "x", "env": {"builds": [1]}}), encoding="utf-8")
        rc, out, err = self.cli("--env", "https://dev.my7c.is+martin", "--run-id", "r-1")
        self.assertEqual(rc, 0, out + err)
        rj = self.run_json()
        self.assertEqual(rj["by"], "x")
        self.assertEqual(rj["env"]["builds"], [1])
        self.assertEqual(rj["env"]["tenant"], "martin")
        self.assertEqual(rj["env"]["app"], "https://dev.my7c.is")

    def test_cli_new_run_refuses_nonempty_steps(self):
        self.steps_dir().mkdir(parents=True)
        (self.steps_dir() / "1.1.json").write_text("{}", encoding="utf-8")
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1")
        self.assertEqual(rc, 1)
        self.assertIn("fresh work folder", out)

    def test_cli_resume(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 0, out + err)
        (self.steps_dir() / "1.1.json").write_text(json.dumps(result("1.1")), encoding="utf-8")
        rc, out, err = self.cli("--resume")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("steps: 1.2", out)
        self.assertIn("resume from phase 0", out)
        self.assertEqual(self.run_json()["id"], "r-1")
        rc, out, err = self.cli("--resume", "--layer", "ui")
        self.assertEqual(rc, 1)
        self.assertIn("recorded layer api", out)

    def test_cli_step_list(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--step", "1.2,1.1")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("steps: 1.1, 1.2", out)
        rj = self.run_json()
        self.assertEqual(rj["scope"]["step"], "1.2,1.1")
        self.assertIs(rj["partial"], True)
        (self.steps_dir() / "1.1.json").write_text(json.dumps(result("1.1")), encoding="utf-8")
        rc, out, err = self.cli("--resume")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("steps: 1.2", out)
        self.assertEqual(self.run_json()["scope"]["step"], "1.2,1.1")

    def test_cli_resume_keeps_recorded_partial(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 0, out + err)
        rj = self.run_json()
        rj["partial"] = True
        (self.wd / "results" / "run.json").write_text(json.dumps(rj), encoding="utf-8")
        rc, out, err = self.cli("--resume")
        self.assertEqual(rc, 0, out + err)
        self.assertIs(self.run_json()["partial"], True)

    def test_cli_resume_refuses_new_run_flags(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 0, out + err)
        before = (self.wd / "results" / "run.json").read_bytes()
        files = sorted(p.name for p in self.steps_dir().iterdir())
        for extra in (("--step", "1.1"), ("--run-id", "r-2"), ("--family", "payroll:x")):
            rc, out, err = self.cli("--resume", *extra)
            self.assertEqual(rc, 1, extra)
            self.assertIn(f"error: {extra[0]} cannot be combined with --resume", out)
            self.assertEqual((self.wd / "results" / "run.json").read_bytes(), before)
            self.assertEqual(sorted(p.name for p in self.steps_dir().iterdir()), files)

    def test_cli_resume_with_nothing_left_keeps_run_closed(self):
        rc, out, err = self.cli("--env", "local", "--run-id", "r-1", "--layer", "api")
        self.assertEqual(rc, 0, out + err)
        for sid in ("1.1", "1.2"):
            (self.steps_dir() / f"{sid}.json").write_text(json.dumps(result(sid)), encoding="utf-8")
        rj = self.run_json()
        del rj["inProgress"]
        (self.wd / "results" / "run.json").write_text(json.dumps(rj), encoding="utf-8")
        rc, out, err = self.cli("--resume")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("steps: (none)", out)
        self.assertIn("nothing left to run", out)
        self.assertNotIn("inProgress", self.run_json())

    def test_cli_resume_without_run_json(self):
        rc, out, err = self.cli("--resume")
        self.assertEqual(rc, 1)
        self.assertIn("nothing to resume", out)

    def test_cli_env_refused_writes_nothing(self):
        rc, out, err = self.cli("--env", "https://my7c.is+t", "--run-id", "r-1")
        self.assertEqual(rc, 1)
        self.assertIn("error:", out)
        res = self.wd / "results"
        self.assertFalse(res.exists() and [p for p in res.rglob("*") if p.is_file()])


if __name__ == "__main__":
    unittest.main()
