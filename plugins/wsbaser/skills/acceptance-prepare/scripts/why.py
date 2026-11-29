#!/usr/bin/env python3
"""Read the shared "Why it exists" domain object from a why.md file.

why.md is free markdown for humans plus exactly one fenced block opened with
```json domain, which holds the domain object (figures, main, side).
"""
import json
import re
from pathlib import Path

BLOCK = re.compile(r"^```json[ \t]+domain[ \t]*\r?\n(.*?)^```[ \t]*$", re.S | re.M)


class WhyError(Exception):
    pass


def load_domain(path):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        raise WhyError(f"'{path}' not found")
    except (OSError, UnicodeDecodeError) as e:
        raise WhyError(f"cannot read '{path}' ({e})")
    blocks = BLOCK.findall(text)
    if not blocks:
        raise WhyError(f"no ```json domain block in '{path}'")
    if len(blocks) > 1:
        raise WhyError(f"{len(blocks)} ```json domain blocks in '{path}'; keep exactly one")
    try:
        dom = json.loads(blocks[0])
    except ValueError as e:
        raise WhyError(f"block in '{path}' is not valid JSON ({e})")
    if not isinstance(dom, dict):
        raise WhyError(f"block in '{path}' is not a JSON object")
    return dom
