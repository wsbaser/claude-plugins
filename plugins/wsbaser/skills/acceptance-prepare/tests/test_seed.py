import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

BASE = "https://dev-acme.example.com"
PASSWORD = "s3cr3t-pw"
ENV = {"ACCEPTANCE_USER": "tester", "ACCEPTANCE_PASSWORD": PASSWORD}
SEED_PY = helpers.SCRIPTS / "seed.py"


def import_seed():
    import seed
    return seed


def make_workdir(tmp, script="seed_ok.py", script_ref=None):
    """Write <tmp>/run-data.json (family-seeded with data.seed.script set) and copy the script in."""
    tmp = Path(tmp)
    d = helpers.load("family-seeded")
    d["data"]["seed"]["script"] = script_ref if script_ref is not None else script
    (tmp / "run-data.json").write_text(json.dumps(d), encoding="utf-8")
    if (helpers.FIXTURES / script).is_file():
        shutil.copy(helpers.FIXTURES / script, tmp / script)
    return tmp


def dry_run(tmp, env=BASE, timeout=120, environ=None):
    """Run seed.run_dry_run quietly; return (ok, log text)."""
    seed = import_seed()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        ok = seed.run_dry_run(Path(tmp), env, timeout=timeout, environ=dict(ENV) if environ is None else environ)
    return ok, (Path(tmp) / "seed-dryrun.log").read_text(encoding="utf-8")


def usage_exit(tmp, env=BASE, environ=None):
    """Call run_dry_run expecting the exit-2 path; return the stderr text."""
    seed = import_seed()
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        with unittest.TestCase().assertRaises(SystemExit) as cm:
            seed.run_dry_run(Path(tmp), env, environ=dict(ENV) if environ is None else environ)
    assert cm.exception.code == 2, cm.exception.code
    return err.getvalue()


def build(tmp):
    proc = subprocess.run(
        [sys.executable, str(helpers.SCRIPTS / "build.py"), str(Path(tmp) / "run-data.json"), str(Path(tmp) / "out.html")],
        capture_output=True, text=True, encoding="utf-8",
    )
    return proc.returncode, proc.stdout + proc.stderr


class DryRun(unittest.TestCase):
    def test_dry_run_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            ok, log = dry_run(tmp)
        self.assertTrue(ok, log)
        lines = log.splitlines()
        self.assertEqual(lines[0], "seed dry run")
        self.assertIn("script: seed_ok.py", lines)
        self.assertIn("env: remote", lines)
        self.assertIn("created: 2", lines)
        self.assertIn("cleanup got 2 records", log)
        self.assertIn("> seed (exit 0)", lines)
        self.assertIn("> cleanup (exit 0)", lines)
        self.assertEqual(lines[-1], "result: ok")
        self.assertTrue(any(l.startswith("sha256: ") and len(l) == 8 + 64 for l in lines), log)
        suffix = next(l for l in lines if l.startswith("suffix: "))[8:]
        self.assertRegex(suffix, r"^DRY[0-9a-f]{4}$")
        self.assertNotIn(BASE, log)
        self.assertNotIn("dev-acme.example.com", log)
        self.assertNotIn(PASSWORD, log)

    def test_password_never_in_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "seed_fail_midway.py")
            ok, log = dry_run(tmp)
        self.assertFalse(ok)
        self.assertNotIn(PASSWORD, log)
        self.assertIn("logging in with password [redacted]", log)
        self.assertIn("login rejected for password='[redacted]'", log)

    def test_failure_midway_still_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "seed_fail_midway.py")
            ok, log = dry_run(tmp)
        self.assertFalse(ok)
        self.assertIn("> seed (exit 1)", log)
        self.assertIn("created: 1", log)
        self.assertIn("cleanup got 1 records", log)
        self.assertEqual(log.splitlines()[-1], "result: failed")

    def test_hang_times_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "seed_hang.py")
            ok, log = dry_run(tmp, timeout=1)
        self.assertFalse(ok)
        self.assertIn("timed out", log)
        self.assertIn("created: 1", log)
        self.assertIn("cleanup got 1 records", log)
        self.assertEqual(log.splitlines()[-1], "result: failed")

    def test_empty_password_does_not_blank_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            err = usage_exit(tmp, environ={"ACCEPTANCE_USER": "tester", "ACCEPTANCE_PASSWORD": ""})
            self.assertFalse((Path(tmp) / "seed-dryrun.log").exists())
        self.assertIn("ACCEPTANCE_PASSWORD", err)

    def test_redact_ignores_empty_values(self):
        seed = import_seed()
        self.assertEqual(seed.redact("created 3 rows", {"ACCEPTANCE_PASSWORD": ""}), "created 3 rows")

    def test_missing_variables_named_without_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            err = usage_exit(tmp, environ={"ACCEPTANCE_PASSWORD": PASSWORD})
        self.assertIn("ACCEPTANCE_USER", err)
        self.assertNotIn(PASSWORD, err)

    def test_script_escape_rejected(self):
        for ref in ("../evil.py", "/tmp/evil.py", "sub/../../evil.py"):
            with self.subTest(ref=ref), tempfile.TemporaryDirectory() as tmp:
                make_workdir(tmp, script_ref=ref)
                err = usage_exit(tmp)
                self.assertIn("data.seed.script must be a relative path inside the workdir", err)
                self.assertFalse((Path(tmp) / "seed-dryrun.log").exists())

    def test_env_local_needs_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            err = usage_exit(tmp, env="local")
        self.assertIn("ACCEPTANCE_BASE", err)

    def test_env_local_uses_base_from_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            ok, log = dry_run(tmp, env="local", environ=dict(ENV, ACCEPTANCE_BASE="http://localhost:5001"))
        self.assertTrue(ok, log)
        self.assertIn("env: local", log.splitlines())
        self.assertNotIn("localhost:5001", log)

    def test_without_dry_run_flag_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            proc = subprocess.run([sys.executable, str(SEED_PY), tmp, "--env", BASE],
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertFalse((Path(tmp) / "seed-dryrun.log").exists())
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("only --dry-run is implemented here; live seeding belongs to acceptance-verify", proc.stderr)

    def test_cli_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            env = {k: v for k, v in __import__("os").environ.items() if not k.startswith("ACCEPTANCE_")}
            env.update(ENV)
            proc = subprocess.run([sys.executable, str(SEED_PY), tmp, "--env", BASE, "--dry-run", "--timeout", "30"],
                                  capture_output=True, text=True, encoding="utf-8", env=env)
            log = (Path(tmp) / "seed-dryrun.log").read_text(encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotIn(PASSWORD, proc.stdout + proc.stderr)
        self.assertNotIn(BASE, proc.stdout + proc.stderr)
        self.assertIn("result: ok", log)


ECHO_SCRIPT = (
    "import json, os, sys\n"
    "if sys.argv[1] == 'seed':\n"
    "    print('CREATED ' + json.dumps({'owner': os.environ['ACCEPTANCE_USER']}))\n"
    "    print('login=' + os.environ['ACCEPTANCE_USER'] + ' pw=' + os.environ['ACCEPTANCE_PASSWORD'])\n"
    "else:\n"
    "    recs = json.loads(sys.stdin.read())\n"
    "    open('cleanup-input.json', 'w').write(json.dumps(recs))\n"
    "    print('cleanup done')\n"
)
GRANDCHILD_SCRIPT = (
    "import subprocess, sys, time\n"
    "if sys.argv[1] == 'seed':\n"
    "    c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
    "    open('grandchild.pid', 'w').write(str(c.pid))\n"
    "    print('CREATED {}')\n"
    "    time.sleep(60)\n"
)


def pid_alive(pid):
    import os
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie still answers kill(0); treat it as gone
        return Path(f"/proc/{pid}/stat").read_text().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


class ShortCredentials(unittest.TestCase):
    """Redaction touches only captured output, so odd credentials cannot corrupt the log's structure."""

    def _run(self, user, password):
        seed = import_seed()
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "echo_seed.py")
            script = Path(tmp) / "echo_seed.py"
            script.write_text(ECHO_SCRIPT, encoding="utf-8")
            digest = seed.sha256_of(script)
            if user is None:  # a login that is a piece of the script's digest
                user = digest[10:16]
            ok, log = dry_run(tmp, environ={"ACCEPTANCE_USER": user, "ACCEPTANCE_PASSWORD": password})
            errs = seed.check_log(log, script)
            cleanup_input = json.loads((Path(tmp) / "cleanup-input.json").read_text(encoding="utf-8"))
        return user, digest, ok, log, errs, cleanup_input

    def _assert_intact(self, user, password):
        user, digest, ok, log, errs, cleanup_input = self._run(user, password)
        lines = log.splitlines()
        self.assertTrue(ok, log)
        self.assertEqual(errs, [], log)
        self.assertEqual(lines[0], "seed dry run")
        self.assertIn("script: echo_seed.py", lines)
        self.assertIn(f"sha256: {digest}", lines)
        self.assertIn("env: remote", lines)
        self.assertTrue(any(l.startswith("suffix: DRY") for l in lines), log)
        self.assertIn("> seed (exit 0)", lines)
        self.assertIn("created: 1", lines)
        self.assertEqual(lines[-1], "result: ok")
        captured = [l for l in lines if l.startswith("  ")]
        self.assertTrue(captured, log)
        bare = [re.sub(r"\[(redacted|user|base|alias)\]", "", l) for l in captured]
        self.assertFalse(any(password in l for l in bare), captured)
        # cleanup gets the records as the script printed them, not the redacted copy
        self.assertEqual(cleanup_input, [{"owner": user}])
        return captured

    def test_login_run_password_ok(self):
        captured = self._assert_intact("run", "ok")
        self.assertIn("  login=[user] pw=[redacted]", captured)

    def test_one_char_password(self):
        self._assert_intact("tester", "e")

    def test_login_inside_digest(self):
        self._assert_intact(None, "s3cr3t-pw")


class ProcessGroup(unittest.TestCase):
    @unittest.skipUnless(__import__("os").name == "posix", "process groups are POSIX only")
    def test_timeout_kills_what_the_script_started(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "spawner.py")
            (Path(tmp) / "spawner.py").write_text(GRANDCHILD_SCRIPT, encoding="utf-8")
            started = time.monotonic()
            ok, log = dry_run(tmp, timeout=2)
            elapsed = time.monotonic() - started
            pid = int((Path(tmp) / "grandchild.pid").read_text())
        time.sleep(0.2)
        self.assertFalse(ok)
        self.assertIn("timed out", log)
        self.assertIn("created: 1", log)
        self.assertLess(elapsed, 20, "the dry run waited for the orphaned child")
        alive = pid_alive(pid)
        if alive:
            __import__("os").kill(pid, 9)
        self.assertFalse(alive, "the seed script's child outlived the timeout")


class CheckLog(unittest.TestCase):
    def test_check_log_ok_and_stale(self):
        seed = import_seed()
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            ok, log = dry_run(tmp)
            script = Path(tmp) / "seed_ok.py"
            self.assertEqual(seed.check_log(log, script), [])
            script.write_text(script.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
            self.assertEqual(seed.check_log(log, script), ["seed script changed after the dry run; run it again"])

    def test_check_log_failed(self):
        seed = import_seed()
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "seed_fail_midway.py")
            ok, log = dry_run(tmp)
            errs = seed.check_log(log, Path(tmp) / "seed_fail_midway.py")
        self.assertIn("seed dry run failed (see seed-dryrun.log)", errs)

    def test_check_log_garbage(self):
        seed = import_seed()
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            errs = seed.check_log("hello\nresult: ok\n", Path(tmp) / "seed_ok.py")
        self.assertTrue(errs)


class BuildSide(unittest.TestCase):
    def test_build_refuses_missing_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("family-seeded", tmp, extra_files=["seed_ok.py"])
        self.assertEqual(code, 1, out)
        self.assertIn("data.seed has no seed-dryrun.log next to run-data.json; "
                      "run scripts/seed.py <workdir> --env <url|local> --dry-run", out)

    def test_build_refuses_missing_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("family-seeded", tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("data.seed.script 'seed_ok.py' not found", out)

    def test_build_refuses_escaping_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, script_ref="../seed_ok.py")
            code, out = build(tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("data.seed.script must be a relative path inside the workdir", out)
        self.assertNotIn("Traceback", out)

    def test_build_refuses_failed_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "seed_fail_midway.py")
            dry_run(tmp)
            code, out = build(tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("seed dry run failed (see seed-dryrun.log)", out)

    def test_build_refuses_stale_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            ok, _ = dry_run(tmp)
            self.assertTrue(ok)
            script = Path(tmp) / "seed_ok.py"
            script.write_text(script.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
            code, out = build(tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("seed script changed after the dry run; run it again", out)

    def test_build_embeds_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp)
            ok, _ = dry_run(tmp)
            self.assertTrue(ok)
            code, out = build(tmp)
            self.assertEqual(code, 0, out)
            html = (Path(tmp) / "out.html").read_text(encoding="utf-8")
            run_data = json.loads((Path(tmp) / "run-data.json").read_text(encoding="utf-8"))
        self.assertIn("seed dry run", html)
        self.assertIn("result: ok", html)
        self.assertIn('"seedLog"', html)
        self.assertNotIn(PASSWORD, html)
        self.assertNotIn("how", run_data)

    def test_log_with_bearer_token_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_workdir(tmp, "leaky_seed.py")
            (Path(tmp) / "leaky_seed.py").write_text(
                "import sys\n"
                "if sys.argv[1] == 'seed':\n"
                "    print('Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123')\n",
                encoding="utf-8")
            ok, log = dry_run(tmp)
            self.assertTrue(ok, log)
            code, out = build(tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("bearer token", out)
        self.assertIn("seed-dryrun.log", out)

    def test_build_refuses_seed_not_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = helpers.load("family-seeded")
            d["data"]["seed"] = "seed_ok.py"
            (Path(tmp) / "run-data.json").write_text(json.dumps(d), encoding="utf-8")
            code, out = build(tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("error: data.seed must be an object", out)

    def test_ticket_page_without_seed_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("ticket-good", tmp)
        self.assertEqual(code, 0, out)


EXTRACT_PY = helpers.SKILL_DIR.parent / "acceptance-verify" / "scripts" / "extract.py"


def published_run_data(tmp):
    """Build a seeded family page in <tmp>/prep, extract its run data the way acceptance-verify does
    into <tmp>/verify, and return that run data."""
    prep, verify = Path(tmp) / "prep", Path(tmp) / "verify"
    prep.mkdir()
    make_workdir(prep)
    ok, log = dry_run(prep)
    assert ok, log
    code, out = build(prep)
    assert code == 0, out
    proc = subprocess.run([sys.executable, str(EXTRACT_PY), str(prep / "out.html"), str(verify)],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.loads((verify / "run-data.json").read_text(encoding="utf-8")), verify


def rebuild(data, out_dir):
    """build.build without base_dir, as acceptance-verify's finish.py calls it. Returns (ok, output)."""
    import build as build_mod
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ok = build_mod.build(data, Path(out_dir) / "rebuilt.html")
    return ok, buf.getvalue()


class EmbeddedSeedLog(unittest.TestCase):
    """A published page's run data carries the log in how.seedLog; acceptance-verify rebuilds from it."""

    def test_rebuild_from_published_page_without_base_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, verify = published_run_data(tmp)
            self.assertIn("result: ok", data["how"]["seedLog"]["text"])
            ok, out = rebuild(data, verify)
            self.assertTrue(ok, out)
            html = (verify / "rebuilt.html").read_text(encoding="utf-8")
        self.assertIn('"seedLog"', html)
        self.assertIn("seed dry run", html)

    def test_embedded_failed_log_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, verify = published_run_data(tmp)
            log = data["how"]["seedLog"]
            log["text"] = log["text"].replace("result: ok", "result: failed")
            ok, out = rebuild(data, verify)
        self.assertFalse(ok, out)
        self.assertIn("seed dry run failed", out)

    def test_embedded_log_with_bearer_token_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, verify = published_run_data(tmp)
            log = data["how"]["seedLog"]
            log["text"] = log["text"].replace("> seed (exit 0)",
                                              "> seed (exit 0)\n  Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123")
            ok, out = rebuild(data, verify)
        self.assertFalse(ok, out)
        self.assertIn("bearer token", out)
        self.assertIn("how.seedLog", out)

    def test_embedded_log_not_a_log_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, verify = published_run_data(tmp)
            data["how"]["seedLog"]["text"] = "hello\nresult: ok\n"
            ok, out = rebuild(data, verify)
        self.assertFalse(ok, out)
        self.assertIn("is not a seed dry-run log", out)

    def test_no_base_dir_and_no_embedded_log_still_refused(self):
        d = helpers.load("family-seeded")
        import build as build_mod
        self.assertIn("data.seed needs the run-data file's location", build_mod.validate(d)[0])


class Template(unittest.TestCase):
    def test_template_renders_seed_log(self):
        js = (helpers.SKILL_DIR / "assets" / "template.js.txt").read_text(encoding="utf-8")
        html = (helpers.SKILL_DIR / "assets" / "template.html").read_text(encoding="utf-8")
        self.assertIn("seedLog", js)
        self.assertIn("how-seed", html)
        self.assertIn(".seed-log", html)


if __name__ == "__main__":
    unittest.main()
