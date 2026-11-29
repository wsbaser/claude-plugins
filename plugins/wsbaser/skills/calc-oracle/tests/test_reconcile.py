import copy
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import golden  # noqa: E402
from reconcile import reconcile  # noqa: E402

ORACLE = {
    "tieBreaker": "rsk-601",
    "sources": [{"id": "rsk"}, {"id": "rsk-601"}, {"id": "efling"}],
    "knownDisagreements": [{
        "path": "Totals.Tax",
        "sources": ["rsk-601", "rsk"],
        "reason": "circular rounds per bracket; calculator sums then rounds",
    }],
}
INP = {"laun": 600000, "pension": 4}


def case(source, key, expected, inp=INP, year=2026):
    return {
        "id": f"{source}-{year}#{key}", "source": source, "sourceRef": "ref",
        "retrievedAt": "2026-11-29", "rateYear": year, "kind": "single",
        "input": copy.deepcopy(inp), "expected": dict(expected), "decisions": [],
    }


class ReconcileTest(unittest.TestCase):
    def test_tie_breaker_value_wins_and_both_recorded(self):
        a = case("rsk", "k", {"Totals.Tax": 113953})
        b = case("rsk-601", "k", {"Totals.Tax": 113952})
        out, decisions, _ = reconcile([a, b], ORACLE)
        for c in out:
            self.assertEqual(c["expected"]["Totals.Tax"], 113952)
            self.assertEqual(len(c["decisions"]), 1)
            d = c["decisions"][0]
            self.assertEqual(d["kept"], {"source": "rsk-601", "caseId": b["id"], "value": 113952})
            self.assertEqual(d["others"], [{"source": "rsk", "caseId": a["id"], "value": 113953}])
            self.assertTrue(d["documented"])
            self.assertEqual(d["reason"], "circular rounds per bracket; calculator sums then rounds")
            self.assertEqual(golden.validate_case(c), [])
        self.assertEqual(len(decisions), 1)
        self.assertEqual(sorted(decisions[0]["caseIds"]), sorted([a["id"], b["id"]]))
        self.assertEqual(decisions[0]["path"], "Totals.Tax")

    def test_undocumented_disagreement_is_flagged(self):
        a = case("rsk", "k", {"Totals.NetPay": 1})
        b = case("rsk-601", "k", {"Totals.NetPay": 2})
        out, decisions, _ = reconcile([a, b], ORACLE)
        d = out[0]["decisions"][0]
        self.assertFalse(d["documented"])
        self.assertEqual(d["reason"], "tie-breaker rsk-601")
        self.assertFalse(decisions[0]["documented"])

    def test_no_tie_breaker_uses_source_order(self):
        a = case("efling", "k", {"Totals.Tax": 5})
        b = case("rsk", "k", {"Totals.Tax": 6})
        out, decisions, _ = reconcile([a, b], ORACLE)
        self.assertEqual([c["expected"]["Totals.Tax"] for c in out], [6, 6])
        d = out[0]["decisions"][0]
        self.assertEqual(d["kept"]["source"], "rsk")
        self.assertEqual(d["reason"], "source order: rsk listed first")
        self.assertFalse(d["documented"])

    def test_agreement_and_different_inputs_make_no_decision(self):
        a = case("rsk", "k", {"Totals.Tax": 7})
        b = case("rsk-601", "k", {"Totals.Tax": 7})
        c = case("rsk-601", "j", {"Totals.Tax": 9}, inp={"laun": 1})
        only = case("rsk", "k", {"Totals.NetPay": 3})
        out, decisions, _ = reconcile([a, b, c], ORACLE)
        self.assertEqual(decisions, [])
        self.assertTrue(all(x["decisions"] == [] for x in out))
        self.assertEqual(out[2]["expected"], {"Totals.Tax": 9})
        out, decisions, _ = reconcile([only, b], ORACLE)
        self.assertEqual(decisions, [])

    def test_different_rate_years_are_separate_groups(self):
        a = case("rsk", "k", {"Totals.Tax": 1}, year=2025)
        b = case("rsk-601", "k", {"Totals.Tax": 2}, year=2026)
        _, decisions, _ = reconcile([a, b], ORACLE)
        self.assertEqual(decisions, [])

    def test_input_is_not_mutated_and_result_is_deterministic(self):
        a = case("rsk", "k", {"Totals.Tax": 113953, "Totals.NetPay": 1})
        b = case("rsk-601", "k", {"Totals.Tax": 113952, "Totals.NetPay": 2})
        cases = [a, b]
        before = copy.deepcopy(cases)
        first = reconcile(cases, ORACLE)
        self.assertEqual(cases, before)
        self.assertEqual(reconcile(cases, ORACLE), first)
        self.assertEqual([d["path"] for d in first[1]], ["Totals.NetPay", "Totals.Tax"])

    def test_others_ordered_by_case_id(self):
        w = case("rsk-601", "k", {"Totals.Tax": 1})
        x = case("rsk", "z", {"Totals.Tax": 2})
        y = case("efling", "a", {"Totals.Tax": 3})
        out, _, _ = reconcile([x, y, w], ORACLE)
        ids = [o["caseId"] for o in out[0]["decisions"][0]["others"]]
        self.assertEqual(ids, sorted(ids))

    def test_same_source_cases_are_never_reconciled(self):
        a = case("rsk", "spouse0", {"Totals.Tax": 113952})
        b = case("rsk", "spouse50", {"Totals.Tax": 90000})
        out, decisions, collisions = reconcile([a, b], ORACLE)
        self.assertEqual([c["expected"]["Totals.Tax"] for c in out], [113952, 90000])
        self.assertTrue(all(c["decisions"] == [] for c in out))
        self.assertEqual(decisions, [])
        self.assertEqual(collisions, [{
            "source": "rsk", "rateYear": 2026, "path": "Totals.Tax",
            "cases": [{"caseId": a["id"], "value": 113952}, {"caseId": b["id"], "value": 90000}]}])

    def test_colliding_source_is_left_out_and_the_others_still_reconcile(self):
        a = case("rsk", "spouse0", {"Totals.Tax": 113952})
        b = case("rsk", "spouse50", {"Totals.Tax": 90000})
        w = case("rsk-601", "k", {"Totals.Tax": 113952})
        x = case("efling", "k", {"Totals.Tax": 113950})
        out, decisions, collisions = reconcile([a, b, w, x], ORACLE)
        self.assertEqual([c["expected"]["Totals.Tax"] for c in out], [113952, 90000, 113952, 113952])
        self.assertEqual([len(c["decisions"]) for c in out], [0, 0, 1, 1])
        self.assertEqual(len(decisions), 1)
        self.assertEqual(sorted(decisions[0]["caseIds"]), sorted([w["id"], x["id"]]))
        self.assertEqual([(c["source"], c["path"]) for c in collisions], [("rsk", "Totals.Tax")])

    def test_same_source_agreeing_duplicates_reconcile_as_one_side(self):
        a = case("rsk", "a", {"Totals.Tax": 5})
        b = case("rsk", "b", {"Totals.Tax": 5})
        w = case("rsk-601", "k", {"Totals.Tax": 6})
        out, decisions, collisions = reconcile([a, b, w], ORACLE)
        self.assertEqual(collisions, [])
        self.assertEqual([c["expected"]["Totals.Tax"] for c in out], [6, 6, 6])
        self.assertEqual([o["caseId"] for o in decisions[0]["others"]], [a["id"], b["id"]])


if __name__ == "__main__":
    unittest.main()
