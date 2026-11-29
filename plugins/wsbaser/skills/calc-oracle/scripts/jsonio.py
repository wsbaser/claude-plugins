"""Decimal-safe JSON: numbers with a fraction are read as Decimal and written back as plain numbers."""
import json
import os
import pathlib
from decimal import Decimal, localcontext


def _number(d):
    if not d.is_finite():
        raise ValueError("cannot serialise non-finite Decimal: %s" % d)
    with localcontext() as ctx:
        ctx.prec = max(len(d.as_tuple().digits), 28)  # normalize() must not round
        text = format(d.normalize(), "f")
    return "0" if text == "-0" else text


def _emit(obj, indent, level):
    if isinstance(obj, Decimal):
        return _number(obj)
    if isinstance(obj, (dict, list, tuple)) and len(obj) == 0:
        return "{}" if isinstance(obj, dict) else "[]"
    if isinstance(obj, dict):
        items = [(k, v) for k, v in obj.items()]
        if indent is None:
            return "{" + ",".join(_str_key(k) + ":" + _emit(v, None, 0) for k, v in items) + "}"
        pad = " " * (indent * (level + 1))
        body = (",\n").join(pad + _str_key(k) + ": " + _emit(v, indent, level + 1) for k, v in items)
        return "{\n" + body + "\n" + " " * (indent * level) + "}"
    if isinstance(obj, (list, tuple)):
        if indent is None:
            return "[" + ",".join(_emit(v, None, 0) for v in obj) + "]"
        pad = " " * (indent * (level + 1))
        body = (",\n").join(pad + _emit(v, indent, level + 1) for v in obj)
        return "[\n" + body + "\n" + " " * (indent * level) + "]"
    return json.dumps(obj, ensure_ascii=False)


def _str_key(k):
    if not isinstance(k, str):
        raise TypeError("JSON object keys must be strings, got %r" % (k,))
    return json.dumps(k, ensure_ascii=False)


def dumps(obj):
    return _emit(obj, 2, 0) + "\n"


def canonical(obj):
    """Compact, key-sorted form used for hashing."""
    return _emit(_sorted(obj), None, 0)


def _sorted(obj):
    if isinstance(obj, dict):
        return {k: _sorted(obj[k]) for k in sorted(obj)}
    if isinstance(obj, (list, tuple)):
        return [_sorted(v) for v in obj]
    return obj


def loads(text):
    return json.loads(text, parse_float=Decimal)


def load_file(path):
    return loads(pathlib.Path(path).read_text(encoding="utf-8-sig"))


def write_text(path, text):
    """Write text atomically: a tmp file in the same directory, then os.replace.

    A crash or a full disk leaves the old file (or none), never a truncated one."""
    path = pathlib.Path(path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def write_file(path, obj):
    write_text(path, dumps(obj))
