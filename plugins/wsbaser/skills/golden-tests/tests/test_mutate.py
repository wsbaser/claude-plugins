import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import mutate  # noqa: E402
from mutate import Mutation, MutationError  # noqa: E402

LINE = "GOLDEN-MISMATCH|c1|Totals.Tax|expected=1|actual=2\n"
LINE2 = "GOLDEN-MISMATCH|c2|Totals.Net|expected=1|actual=3\n"
ORIGINAL = b"\xef\xbb\xbfclass A {\r\n  int Rate = 10;\r\n  int Other = 5;\r\n}\r\n"


class MutateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.file = self.tmp / "Calc.cs"
        self.file.write_bytes(ORIGINAL)
        self.bak = Path(str(self.file) + ".golden-mutate.bak")
        self.log = self.tmp / "mutation.log"
        self.m = Mutation(self.file, "Rate = 10;", "Rate = 11;")

    def runner(self, base="", mutated="", mutated_on="Rate = 11;"):
        def run():
            text = self.file.read_text(encoding="utf-8-sig")
            out = mutated if mutated_on in text else base
            return (1 if out else 0), out
        return run

    def check(self, runner, m=None):
        return mutate.run_check(m or self.m, runner, self.log, "2026-01-02")

    def assertUntouched(self):
        self.assertEqual(self.file.read_bytes(), ORIGINAL)
        self.assertFalse(self.bak.exists())

    def test_detected_when_new_failures_appear_over_a_red_baseline(self):
        r = self.runner(LINE, LINE + LINE2)
        self.assertEqual(self.check(r), "DETECTED")
        self.assertUntouched()
        code = mutate.main(
            ["--file", str(self.file), "--find", "Rate = 10;", "--replace", "Rate = 11;",
             "--project", str(self.tmp), "--golden", str(self.tmp), "--today", "2026-01-02"],
            runner=r)
        self.assertEqual(code, 0)

    def test_not_detected_when_failures_equal_baseline(self):
        self.assertEqual(self.check(self.runner(LINE, LINE)), "NOT_DETECTED")
        self.assertUntouched()

    def test_failed_count_increase_alone_detects(self):
        r = self.runner("Failed!  - Failed:     1, Passed: 5", "Failed!  - Failed:     3, Passed: 3")
        self.assertEqual(self.check(r), "DETECTED")

    def test_build_error_is_inconclusive_not_detected(self):
        r = self.runner(LINE, "Calc.cs(2): error CS1002: ; expected\n" + LINE2)
        self.assertEqual(self.check(r), "INCONCLUSIVE")
        self.assertUntouched()

    def test_baseline_build_error_never_mutates(self):
        calls = []

        def r():
            calls.append(self.file.read_bytes())
            return 1, "Build FAILED."
        self.assertEqual(self.check(r), "INCONCLUSIVE")
        self.assertEqual(calls, [ORIGINAL])
        self.assertUntouched()

    def test_file_restored_byte_for_byte_with_crlf_and_bom(self):
        self.assertEqual(self.check(self.runner("", LINE)), "DETECTED")
        self.assertEqual(self.file.read_bytes(), ORIGINAL)
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),
                         hashlib.sha256(ORIGINAL).hexdigest())

    def test_mutation_edits_only_the_found_text_bytes(self):
        sha = mutate.apply_mutation(self.m)
        self.assertEqual(sha, hashlib.sha256(ORIGINAL).hexdigest())
        self.assertEqual(self.file.read_bytes(), ORIGINAL.replace(b"Rate = 10;", b"Rate = 11;"))
        mutate.revert(self.m, sha)
        self.assertUntouched()

    def test_runner_exception_still_reverts_and_removes_backup(self):
        def r():
            if b"Rate = 11;" in self.file.read_bytes():
                raise RuntimeError("boom")
            return 0, ""
        with self.assertRaises(RuntimeError):
            self.check(r)
        self.assertUntouched()

    def test_refuses_find_absent_twice_multiline_or_equal(self):
        self.file.write_bytes(ORIGINAL + b"int Rate = 10;\r\n")
        before = self.file.read_bytes()
        for find, rep in [("Nope", "x"), ("Rate = 10;", "x"), ("a\nb", "x"),
                          ("Other", "a\nb"), ("Other", "Other")]:
            with self.assertRaises(MutationError, msg=find):
                mutate.apply_mutation(Mutation(self.file, find, rep))
            with self.assertRaises(MutationError):
                self.check(lambda: (0, ""), Mutation(self.file, find, rep))
            self.assertEqual(self.file.read_bytes(), before)
            self.assertFalse(self.bak.exists())

    def test_refuses_stale_backup(self):
        self.bak.write_bytes(b"old")
        with self.assertRaises(MutationError) as cm:
            mutate.apply_mutation(self.m)
        self.assertIn("git checkout --", str(cm.exception))
        self.assertEqual(self.file.read_bytes(), ORIGINAL)
        self.assertEqual(self.bak.read_bytes(), b"old")

    def test_final_run_differing_from_baseline_is_revert_differs(self):
        runs = []

        def r():
            runs.append(1)
            mutated = b"Rate = 11;" in self.file.read_bytes()
            out = LINE if mutated or len(runs) == 3 else ""
            return (1 if out else 0), out
        self.assertEqual(self.check(r), "REVERT_DIFFERS")
        self.assertUntouched()

    def test_log_is_written_with_verdict_and_new_failures(self):
        r = self.runner(LINE, LINE + LINE2)
        self.check(r)
        first = self.log.read_bytes()
        text = first.decode()
        for needle in ["2026-01-02", str(self.file), "Rate = 10;", "Rate = 11;",
                       "DETECTED", "GOLDEN-MISMATCH|c2|Totals.Net", "sha256"]:
            self.assertIn(needle, text)
        self.check(r)
        self.assertEqual(self.log.read_bytes(), first)

    def test_main_exit_codes(self):
        def args(find="Rate = 10;"):
            return ["--file", str(self.file), "--find", find, "--replace", "Rate = 11;",
                    "--project", str(self.tmp), "--golden", str(self.tmp), "--today", "2026-01-02"]
        self.assertEqual(mutate.main(args(), runner=self.runner("", LINE)), 0)
        self.assertEqual(mutate.main(args(), runner=self.runner(LINE, LINE)), 1)
        self.assertEqual(mutate.main(args(), runner=self.runner("", "error CS1002")), 2)
        self.assertEqual(mutate.main(args("Absent"), runner=self.runner()), 2)
        self.assertTrue((self.tmp / "mutation.log").exists())
        with mock.patch("shutil.which", return_value=None):
            self.assertEqual(mutate.main(args()), 2)
        self.assertUntouched()

    def test_runner_error_and_revert_failure_are_both_visible(self):
        def r():
            if b"Rate = 11;" in self.file.read_bytes():
                self.bak.unlink()
                raise RuntimeError("boom")
            return 0, ""
        with self.assertRaises(RuntimeError) as cm:
            self.check(r)
        notes = " ".join(cm.exception.__notes__)
        self.assertIn("revert failed", notes)
        self.assertIn("git checkout -- ", notes)

    def test_missing_backup_on_revert_is_revert_differs_with_instruction(self):
        def r():
            if b"Rate = 11;" in self.file.read_bytes():
                self.bak.unlink()
            return 0, ""
        self.assertEqual(self.check(r), "REVERT_DIFFERS")
        self.assertIn("git checkout -- ", self.log.read_text())
        with self.assertRaises(MutationError) as cm:
            mutate.revert(self.m, "x")
        self.assertIn("git checkout -- ", str(cm.exception))

    def test_revert_hash_mismatch_is_revert_differs(self):
        def r():
            if b"Rate = 11;" in self.file.read_bytes():
                self.bak.write_bytes(b"tampered")
            return 0, ""
        self.assertEqual(self.check(r), "REVERT_DIFFERS")

    def test_failed_write_in_apply_restores_file_and_backup(self):
        real = Path.write_bytes

        def flaky(path, data):
            if b"Rate = 11;" in data:
                raise OSError("disk full")
            return real(path, data)
        with mock.patch.object(Path, "write_bytes", flaky):
            with self.assertRaises(OSError):
                mutate.apply_mutation(self.m)
        self.assertUntouched()

    def test_keyboard_interrupt_still_reverts(self):
        def r():
            if b"Rate = 11;" in self.file.read_bytes():
                raise KeyboardInterrupt
            return 0, ""
        with self.assertRaises(KeyboardInterrupt):
            self.check(r)
        self.assertUntouched()

    def test_nonzero_exit_with_nothing_readable_is_inconclusive(self):
        r = self.runner(LINE, "error MSB3021: unable to copy\nNo test is available")
        self.assertEqual(self.check(r), "INCONCLUSIVE")
        self.assertUntouched()

    def test_baseline_nonzero_with_nothing_readable_never_mutates(self):
        calls = []

        def r():
            calls.append(self.file.read_bytes())
            return 1, "error NU1101: Unable to find package"
        self.assertEqual(self.check(r), "INCONCLUSIVE")
        self.assertEqual(calls, [ORIGINAL])

    def test_empty_find_is_refused(self):
        with self.assertRaises(MutationError):
            mutate.apply_mutation(Mutation(self.file, "", "x"))
        self.assertUntouched()

    def test_dotnet_runner_builds_the_command(self):
        built = mock.Mock(returncode=0, stdout="built\n", stderr="")
        done = mock.Mock(returncode=1, stdout="out\n", stderr="err\n")
        with mock.patch("subprocess.run", side_effect=[built, done]) as run:
            code, out = mutate.dotnet_runner(Path("proj"), "Flt")()
        build, test = [c[0][0] for c in run.call_args_list]
        self.assertEqual(build, ["dotnet", "build", "proj", "--no-incremental"])
        self.assertEqual(test[:3], ["dotnet", "test", "proj"])
        self.assertIn("--no-build", test)
        self.assertEqual(test[test.index("--filter") + 1], "Flt")
        self.assertNotIn("--no-incremental", test)
        self.assertEqual(code, 1)
        self.assertIn("out", out)
        self.assertIn("err", out)

    def test_dotnet_runner_stops_when_build_fails(self):
        done = mock.Mock(returncode=1, stdout="error CS1002\n", stderr="")
        with mock.patch("subprocess.run", return_value=done) as run:
            code, out = mutate.dotnet_runner(Path("proj"))()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(code, 1)
        self.assertIn("error CS1002", out)

    def test_build_broken_recognises_msbuild_and_sdk_errors(self):
        for s in ("error CS1002", "error MSB3202: x", "error NETSDK1004: y", "Build FAILED"):
            self.assertTrue(mutate._build_broken(s), s)
        self.assertFalse(mutate._build_broken("Passed: 3"))


if __name__ == "__main__":
    unittest.main()
