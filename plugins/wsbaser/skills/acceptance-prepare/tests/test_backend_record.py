"""results step `backend`: every pass or fail says whether its checked request and set-up were real; mocks say why."""
import unittest

import helpers  # noqa: F401  (puts scripts/ on sys.path)
import build


def validate(step, workarounds=()):
    errors, warnings = [], []
    res = {"run": {"id": "r-1", "workarounds": list(workarounds)}, "steps": {"1.1": step}}
    build.validate_results(res, ["1.1"], {}, None, set(), errors, warnings, [{"id": "1.1", "ac": ["AC1"]}])
    return errors, warnings


PASS = {"status": "pass", "method": "observed", "summary": "ok"}
STUB = {"name": "status-stub", "what": "answers GET /status", "kind": "mock"}


class BackendRecord(unittest.TestCase):
    def test_real_is_clean(self):
        errors, warnings = validate(dict(PASS, backend={"request": "real", "setup": "real"}))
        self.assertEqual(errors, [])
        self.assertFalse([w for w in warnings if "backend" in w])

    def test_missing_backend_warns(self):
        errors, warnings = validate(dict(PASS))
        self.assertEqual(errors, [])
        self.assertTrue(any("no backend record" in w for w in warnings))

    def test_missing_backend_with_mock_workaround_is_an_error(self):
        errors, _ = validate(dict(PASS, workarounds=["status-stub"]), [STUB])
        self.assertTrue(any("no backend record" in e and "status-stub" in e for e in errors))

    def test_real_with_mock_workaround_is_an_error(self):
        errors, _ = validate(dict(PASS, workarounds=["status-stub"], backend={"request": "real", "setup": "real"}), [STUB])
        self.assertTrue(any("request and setup are real" in e for e in errors))

    def test_mocked_needs_why_and_mocks(self):
        errors, _ = validate(dict(PASS, backend={"request": "mocked", "setup": "mocked"}))
        self.assertTrue(any("needs 'why'" in e for e in errors))
        self.assertTrue(any("mocks.request" in e for e in errors))
        self.assertTrue(any("mocks.setup" in e for e in errors))

    def test_mocked_with_reason_is_clean(self):
        b = {"request": "mocked", "setup": "real", "why": "Dev answers 500 on activate.",
             "mocks": {"request": ["GET /status -> 1 (on)"]}}
        errors, _ = validate(dict(PASS, workarounds=["status-stub"], backend=b), [STUB])
        self.assertEqual(errors, [])

    def test_unknown_mode_and_kind(self):
        errors, _ = validate(dict(PASS, backend={"request": "stubbed", "setup": "real"}), [dict(STUB, kind="fake")])
        self.assertTrue(any("request and setup, each real or mocked" in e for e in errors))
        self.assertTrue(any("kind must be mock" in e for e in errors))

    def test_setup_mocked_request_real_is_clean(self):
        b = {"request": "real", "setup": "mocked", "why": "Reaching step 5 needs shared data edits.",
             "mocks": {"setup": ["GET /onboarding -> steps 1-4 done"]}}
        errors, _ = validate(dict(PASS, workarounds=["status-stub"], backend=b), [STUB])
        self.assertEqual(errors, [])

    def test_workaround_without_kind_counts_as_mock(self):
        stub = {"name": "status-stub", "what": "answers GET /status"}
        errors, warnings = validate(dict(PASS, workarounds=["status-stub"], backend={"request": "real", "setup": "real"}), [stub])
        self.assertTrue(any("request and setup are real" in e for e in errors))
        self.assertTrue(any("no kind; treated as mock" in w for w in warnings))

    def test_manual_step_needs_no_backend(self):
        errors, warnings = validate({"status": "skip", "summary": "left out"})
        self.assertFalse([m for m in errors + warnings if "backend" in m])


if __name__ == "__main__":
    unittest.main()
