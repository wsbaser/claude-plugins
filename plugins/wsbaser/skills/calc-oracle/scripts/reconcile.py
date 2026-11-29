"""Cross-source reconciliation: the tie-breaker's value wins where sources differ."""
import copy

from golden import input_hash


def _rank(oracle, source):
    order = [s["id"] for s in oracle.get("sources", [])]
    return order.index(source) if source in order else len(order)


def _documented(oracle, path, winner_source, other_sources):
    involved = {winner_source, *other_sources}
    for kd in oracle.get("knownDisagreements", []) or []:
        if kd.get("path") == path and involved <= set(kd.get("sources", [])):
            return kd.get("reason", ""), True
    return None, False


def reconcile(cases, oracle):
    """Return (cases, decisions, collisions); inputs are not mutated.

    Cases are grouped by (rateYear, input hash), and only cases of different
    sources are reconciled. For each path, a source holding two or more cases
    with unequal values is an input collision: the input model cannot tell
    those cases apart, so they are left untouched and reported in `collisions`
    (one entry per source and path) instead. Among the remaining cases, a path
    present in two or more sources with unequal values gets one winner: the
    tie-breaker's case, else the earliest source in oracle order, ties by
    smallest case id. Every remaining case holding the path is set to the
    winner's value and gets the decision appended. Decisions and collisions
    are returned in order of the group's first appearance in `cases`, then by
    path (collisions then by source).
    """
    out = copy.deepcopy(cases)
    tie = oracle.get("tieBreaker")
    groups = {}
    for c in out:
        groups.setdefault((c["rateYear"], input_hash(c["input"])), []).append(c)

    decisions, collisions = [], []
    for members in groups.values():
        paths = sorted({p for c in members for p in c["expected"]})
        for path in paths:
            have = sorted((c for c in members if path in c["expected"]), key=lambda c: c["id"])
            by_source = {}
            for c in have:
                by_source.setdefault(c["source"], []).append(c)
            for source in sorted(by_source):
                mine = by_source[source]
                if len({c["expected"][path] for c in mine}) > 1:
                    collisions.append({"source": source, "rateYear": mine[0]["rateYear"],
                                       "path": path,
                                       "cases": [{"caseId": c["id"], "value": c["expected"][path]}
                                                 for c in mine]})
                    del by_source[source]
            have = [c for c in have if c["source"] in by_source]
            if len(by_source) < 2 or len({c["expected"][path] for c in have}) == 1:
                continue
            tie_cases = [c for c in have if c["source"] == tie]
            if tie_cases:
                winner = tie_cases[0]
                fallback = f"tie-breaker {tie}"
            else:
                winner = min(have, key=lambda c: (_rank(oracle, c["source"]), c["id"]))
                fallback = f"source order: {winner['source']} listed first"
            value = winner["expected"][path]
            others = [{"source": c["source"], "caseId": c["id"], "value": c["expected"][path]}
                      for c in have if c["expected"][path] != value]
            reason, documented = _documented(oracle, path, winner["source"],
                                             [o["source"] for o in others])
            if not documented:
                reason = fallback
            kept = {"source": winner["source"], "caseId": winner["id"], "value": value}
            for c in have:
                c["expected"][path] = value
                c["decisions"].append({"path": path, "kept": dict(kept),
                                       "others": copy.deepcopy(others),
                                       "reason": reason, "documented": documented})
            decisions.append({"path": path, "kept": kept, "others": others,
                              "reason": reason, "documented": documented,
                              "caseIds": [c["id"] for c in have]})
    return out, decisions, collisions
