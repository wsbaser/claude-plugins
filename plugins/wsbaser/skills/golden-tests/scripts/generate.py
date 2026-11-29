"""Generate GoldenCaseTests.cs from a golden pack (oracle.yaml names the core)."""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pack as packmod  # noqa: E402  (puts calc-oracle scripts on sys.path)
import jsonio  # noqa: E402
import protocol  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "GoldenCaseTests.cs.tmpl"
_NS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")


def default_namespace(core_type):
    parts = core_type.split(".")
    if len(parts) < 2 or not all(parts):
        raise ValueError(f"cannot derive a namespace from {core_type!r}: need at least two segments")
    return ".".join(parts[:2]) + ".Tests.Golden"


def render(pack, namespace):
    core = pack.oracle["pureCore"]
    tokens = {
        "Namespace": namespace,
        "InputType": pack.oracle["inputType"],
        "CoreType": core["type"],
        "CoreMethod": core["method"],
        "MismatchKind": protocol.MISMATCH,
        "KnownChangedKind": protocol.KNOWN_CHANGED,
        "UnresolvedToken": protocol.UNRESOLVED,
    }
    text = TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
    for k, v in tokens.items():
        text = text.replace(f"@@{k}@@", v)
    left = re.findall(r"@@\w+@@", text)
    if left:
        raise ValueError(f"unreplaced template tokens: {sorted(set(left))}")
    return text


def _glob_regex(pattern):
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**\\", i):
            out.append("(.*\\\\)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^\\\\]*")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z", re.IGNORECASE)


def csproj_has_case_items(text):
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return False
    patterns = []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag not in ("None", "Content"):
            continue
        copy = el.get("CopyToOutputDirectory")
        for child in el:
            if child.tag.rsplit("}", 1)[-1] == "CopyToOutputDirectory":
                copy = (child.text or "").strip()
        if not copy or copy == "Never":
            continue
        for attr in ("Include", "Update"):
            for p in (el.get(attr) or "").split(";"):
                p = p.strip().replace("/", "\\")
                if p:
                    patterns.append(_glob_regex(p))
    return (any(rx.match("Golden\\cases\\x.json") for rx in patterns)
            and any(rx.match("Golden\\known.json") for rx in patterns))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("golden_dir")
    ap.add_argument("--out")
    ap.add_argument("--namespace")
    ap.add_argument("--csproj")
    args = ap.parse_args(argv)
    try:
        pack = packmod.load_pack(args.golden_dir)
    except packmod.PackError as e:
        for line in e.errors:
            print(line)
        return 2
    try:
        ns = args.namespace or default_namespace(pack.oracle["pureCore"]["type"])
        if not _NS_RE.fullmatch(ns):
            raise ValueError(f"{ns!r} is not a valid namespace")
        text = render(pack, ns)
    except ValueError as e:
        print(f"error: {e}")
        return 2
    golden_dir = Path(args.golden_dir)
    out_dir = Path(args.out) if args.out else golden_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "GoldenCaseTests.cs"
    data = text.encode("utf-8")
    if not (target.exists() and target.read_bytes() == data):
        jsonio.write_text(target, text)
    known_path = golden_dir / "known.json"
    if not known_path.exists():
        jsonio.write_text(known_path, "{}\n")
    n_known = sum(1 for c in pack.cases if "known" in c)
    print(f"generated GoldenCaseTests.cs: {len(pack.cases)} cases ({n_known} known), "
          f"{len(pack.skipped_sequences)} sequence cases skipped")
    if args.csproj:
        try:
            has = csproj_has_case_items(Path(args.csproj).read_text(encoding="utf-8"))
        except OSError:
            has = False
        if not has:
            print(f"WARNING: {args.csproj} has no content item for Golden\\cases\\*.json and "
                  "Golden\\known.json; add the item shown in references/generated-tests.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
