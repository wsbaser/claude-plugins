import tempfile
import unittest
from pathlib import Path

import helpers


class BuildRegression(unittest.TestCase):
    def test_ticket_good_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("ticket-good", tmp)
            self.assertEqual(code, 0, out)
            self.assertIn("built ", out)
            self.assertTrue((Path(tmp) / "out.html").is_file())

    def test_credential_in_run_data_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = helpers.run_build("credential-in-run-data", tmp)
            self.assertEqual(code, 1, out)
            self.assertIn("error: looks like a bearer token", out)

    def test_family_good_fixture_loads(self):
        self.assertEqual(helpers.load("family-good")["meta"]["scope"], "family")


if __name__ == "__main__":
    unittest.main()
