"""Failure-line protocol shared by the golden-test harness and its parser."""
import re
from dataclasses import dataclass

MISMATCH = "GOLDEN-MISMATCH"
KNOWN_CHANGED = "KNOWN-CHANGED"
UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True)
class Failure:
    kind: str
    case_id: str
    path: str
    expected: int
    actual: int | None  # None means unresolved


def format_line(f: Failure) -> str:
    actual = UNRESOLVED if f.actual is None else str(f.actual)
    return f"{f.kind}|{f.case_id}|{f.path}|expected={f.expected}|actual={actual}"


_LINE = re.compile(
    r"^[ \t]*(GOLDEN-MISMATCH|KNOWN-CHANGED|UNRESOLVED)\|([^|\r\n]+)\|([^|\r\n]+)"
    r"\|expected=(-?\d+)\|actual=(-?\d+|UNRESOLVED)[ \t]*$",
    re.MULTILINE)


def parse_failures(text: str) -> list[Failure]:
    seen = set()
    out = []
    for m in _LINE.finditer(text):
        kind, case_id, path, exp, act = m.groups()
        key = (kind, case_id, path)
        if key in seen:
            continue
        seen.add(key)
        out.append(Failure(kind, case_id, path, int(exp),
                           None if act == UNRESOLVED else int(act)))
    return out
