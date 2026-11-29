import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from protocol import (  # noqa: E402
    KNOWN_CHANGED, MISMATCH, UNRESOLVED, Failure, format_line, parse_failures)


class ProtocolTest(unittest.TestCase):
    def test_round_trip(self):
        for exp, act in [(1, 2), (-5, -7), (0, 0)]:
            f = Failure(MISMATCH, "a#b", "Totals.Tax", exp, act)
            self.assertEqual(parse_failures(format_line(f)), [f])

    def test_format(self):
        self.assertEqual(format_line(Failure(MISMATCH, "a#b", "P", 1, 2)),
                         "GOLDEN-MISMATCH|a#b|P|expected=1|actual=2")

    def test_unresolved_actual_is_none(self):
        f = Failure(UNRESOLVED, "c", "P", 3, None)
        self.assertEqual(format_line(f), "UNRESOLVED|c|P|expected=3|actual=UNRESOLVED")
        self.assertEqual(parse_failures(format_line(f)), [f])
        self.assertIsNone(parse_failures(format_line(f))[0].actual)

    def test_parse_ignores_noise_and_quoted_echo(self):
        text = ('  Failed Test [12 ms]\n'
                '      GOLDEN-MISMATCH|a#b|Totals.Tax|expected=1|actual=2\n'
                '      , but found 1 item(s):\n'
                '    "GOLDEN-MISMATCH|a#b|Totals.Tax|expected=1|actual=2"\n'
                '  unrelated line\n')
        self.assertEqual(parse_failures(text),
                         [Failure(MISMATCH, "a#b", "Totals.Tax", 1, 2)])

    def test_parse_realistic_xunit_assert_fail_message(self):
        a = Failure(MISMATCH, "a#b", "Totals.Tax", 1, 2)
        b = Failure(UNRESOLVED, "a#b", "Totals.Net", 3, None)
        lines = "\n".join([format_line(a), format_line(b), "NOTE a#b: boom"])
        text = ("  Failed Golden_cases_match_the_oracle(caseId: \"a#b\") [5 ms]\n"
                "    Error Message:\n"
                "     Assert.Fail() Failure\n"
                + "".join("     " + ln + "\n" for ln in lines.split("\n")) +
                "    Stack Trace:\n"
                "       at Tests.GoldenCaseTests.Verify(String kind) in /src/GoldenCaseTests.cs:line 317\n")
        self.assertEqual(parse_failures(text), [a, b])

    def test_fluentassertions_wrapping_would_hide_lines(self):
        # documents why the template uses Assert.Fail: FA 7.x wraps first and last line
        line = format_line(Failure(MISMATCH, "a", "P", 1, 2))
        self.assertEqual(parse_failures("Expected x to be empty because " + line
                                        + ", but found at least one item {\"x\"}."), [])

    def test_parse_dedupes_in_order(self):
        text = "\n".join([
            format_line(Failure(MISMATCH, "b", "P", 1, 2)),
            format_line(Failure(MISMATCH, "a", "P", 1, 2)),
            format_line(Failure(MISMATCH, "b", "P", 9, 9)),
        ])
        self.assertEqual([f.case_id for f in parse_failures(text)], ["b", "a"])
        self.assertEqual(parse_failures(text)[0].expected, 1)

    def test_two_kinds_are_distinct(self):
        text = "\n".join([
            format_line(Failure(MISMATCH, "a", "P", 1, 2)),
            format_line(Failure(KNOWN_CHANGED, "a", "P", 1, 2)),
        ])
        self.assertEqual([f.kind for f in parse_failures(text)],
                         [MISMATCH, KNOWN_CHANGED])

    def test_parse_accepts_crlf(self):
        text = ("noise\r\n" + format_line(Failure(MISMATCH, "a", "P", 1, 2)) + "\r\n"
                + format_line(Failure(KNOWN_CHANGED, "b", "P", 3, None)) + "\r\n")
        self.assertEqual([f.case_id for f in parse_failures(text)], ["a", "b"])
