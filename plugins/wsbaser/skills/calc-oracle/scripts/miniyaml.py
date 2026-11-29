"""Loader for the small YAML subset used by oracle.yaml.

Supported: block mappings/sequences (spaces), plain/single/double-quoted scalars,
one-line flow sequences and mappings of scalars, '#' comments, blank lines.
Scalars: int, Decimal (digits.digits), bool, null/~/empty, otherwise str.
"""
import re
import pathlib
from decimal import Decimal

_INT = re.compile(r"-?\d+\Z")
_DEC = re.compile(r"-?\d+\.\d+\Z")


class YamlError(ValueError):
    def __init__(self, line, message):
        super().__init__("line %d: %s" % (line, message))
        self.line = line


def _strip_comment(s, lineno):
    quote = None
    i = 0
    while i < len(s):
        c = s[i]
        if quote == '"':
            if c == "\\":
                i += 1
            elif c == '"':
                quote = None
        elif quote == "'":
            if c == "'":
                quote = None
        elif c in "\"'" and (i == 0 or s[i - 1] in " \t[{,:-"):
            quote = c
        elif c == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i]
        i += 1
    return s


def _tokenize(text):
    lines = []
    for n, raw in enumerate(text.split("\n"), 1):
        raw = raw.rstrip("\r")
        stripped = raw.lstrip(" ")
        lead = raw[: len(raw) - len(stripped)]
        if stripped[:1] == "\t":
            raise YamlError(n, "tab in indentation")
        content = _strip_comment(stripped, n).rstrip()
        if not content:
            continue
        if raw.startswith("---") or raw.startswith("..."):
            raise YamlError(n, "multi-document markers are not supported")
        lines.append([n, len(lead), content])
    return lines


_ESC = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "/": "/", "0": "\0"}


def _read_quoted(s, i, n):
    q = s[i]
    out = []
    i += 1
    while i < len(s):
        c = s[i]
        if q == '"' and c == "\\":
            i += 1
            if i >= len(s) or s[i] not in _ESC:
                raise YamlError(n, "unsupported escape in double-quoted string")
            out.append(_ESC[s[i]])
        elif c == q:
            if q == "'" and s[i + 1:i + 2] == "'":
                out.append("'")
                i += 1
            else:
                return "".join(out), i + 1
        else:
            out.append(c)
        i += 1
    raise YamlError(n, "unterminated quoted string")


def _plain(tok, n):
    if tok[:1] in "|>":
        raise YamlError(n, "block scalars (| >) are not supported")
    if tok[:1] == "&":
        raise YamlError(n, "anchors are not supported")
    if tok[:1] == "*":
        raise YamlError(n, "aliases are not supported")
    if tok[:1] == "!":
        raise YamlError(n, "tags are not supported")
    if tok in ("", "null", "~"):
        return None
    if tok == "true":
        return True
    if tok == "false":
        return False
    if _INT.match(tok):
        return int(tok)
    if _DEC.match(tok):
        return Decimal(tok)
    return tok


def _scalar(s, n):
    s = s.strip()
    if s[:1] in ("'", '"'):
        val, end = _read_quoted(s, 0, n)
        if s[end:].strip():
            raise YamlError(n, "unexpected text after quoted string")
        return val
    if s[:1] in "[{":
        val, end = _flow(s, 0, n)
        if s[end:].strip():
            raise YamlError(n, "unexpected text after flow collection")
        return val
    return _plain(s, n)


def _skip(s, i):
    while i < len(s) and s[i] == " ":
        i += 1
    return i


def _flow_item(s, i, n, stops):
    i = _skip(s, i)
    if i >= len(s):
        raise YamlError(n, "unterminated flow collection")
    if s[i] in "'\"":
        return _read_quoted(s, i, n)
    if s[i] in "[{":
        return _flow(s, i, n)
    j = i
    while j < len(s) and s[j] not in stops:
        j += 1
        if s[j - 1] == ":" and (j >= len(s) or s[j] == " ") and ":" in stops:
            j -= 1
            break
    return _plain(s[i:j].strip(), n), j


def _flow(s, i, n):
    close = "]" if s[i] == "[" else "}"
    is_map = close == "}"
    i += 1
    result = {} if is_map else []
    i = _skip(s, i)
    if i < len(s) and s[i] == close:
        return result, i + 1
    while True:
        if is_map:
            key, i = _flow_item(s, i, n, ",}:")
            i = _skip(s, i)
            if i >= len(s) or s[i] != ":":
                raise YamlError(n, "expected ':' in flow mapping")
            if not isinstance(key, str):
                key = _key_text(key)
            if key in result:
                raise YamlError(n, "duplicate key %r" % key)
            val, i = _flow_item(s, i + 1, n, ",}")
            result[key] = val
        else:
            val, i = _flow_item(s, i, n, ",]")
            result.append(val)
        i = _skip(s, i)
        if i >= len(s):
            raise YamlError(n, "unterminated flow collection")
        if s[i] == ",":
            i = _skip(s, i + 1)
            continue
        if s[i] == close:
            return result, i + 1
        raise YamlError(n, "unexpected character %r in flow collection" % s[i])


def _key_text(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def _split_key(content, n):
    """Return (key, rest) when content is 'key: rest' / 'key:', else None."""
    if content[:1] in ("'", '"'):
        key, end = _read_quoted(content, 0, n)
        rest = content[end:]
        if rest[:1] == ":" and (len(rest) == 1 or rest[1] == " "):
            return key, rest[1:].strip()
        return None
    if content[:1] in "[{":
        return None
    i = 0
    while i < len(content):
        if content[i] == ":" and (i + 1 == len(content) or content[i + 1] == " "):
            key = content[:i].strip()
            if key[:1] in "&*!|>":
                raise YamlError(n, "unsupported syntax in key")
            return key, content[i + 1:].strip()
        i += 1
    return None


class _Parser:
    def __init__(self, lines):
        self.lines = lines
        self.pos = 0

    def peek(self):
        return self.lines[self.pos] if self.pos < len(self.lines) else None

    def parse_block(self, indent):
        n, ind, content = self.peek()
        if ind != indent:
            raise YamlError(n, "bad indentation")
        if content == "-" or content.startswith("- "):
            return self.parse_seq(indent)
        if _split_key(content, n) is not None:
            return self.parse_map(indent)
        self.pos += 1
        return _scalar(content, n)

    def parse_seq(self, indent):
        out = []
        while True:
            cur = self.peek()
            if cur is None or cur[1] < indent:
                return out
            n, ind, content = cur
            if ind > indent:
                raise YamlError(n, "bad indentation")
            if not (content == "-" or content.startswith("- ")):
                return out
            rest = content[1:]
            stripped = rest.lstrip(" ")
            if not stripped:
                self.pos += 1
                nxt = self.peek()
                if nxt is not None and nxt[1] > indent:
                    out.append(self.parse_block(nxt[1]))
                else:
                    out.append(None)
                continue
            # re-anchor the item content at its own column and parse it as a block
            cur[1] = indent + 1 + (len(rest) - len(stripped))
            cur[2] = stripped
            out.append(self.parse_block(cur[1]))

    def parse_map(self, indent):
        out = {}
        while True:
            cur = self.peek()
            if cur is None or cur[1] < indent:
                return out
            n, ind, content = cur
            if ind > indent:
                raise YamlError(n, "bad indentation")
            if content == "-" or content.startswith("- "):
                return out
            kv = _split_key(content, n)
            if kv is None:
                raise YamlError(n, "expected 'key: value'")
            key, rest = kv
            if key in out:
                raise YamlError(n, "duplicate key %r" % key)
            self.pos += 1
            if rest:
                out[key] = _scalar(rest, n)
                nxt = self.peek()
                if nxt is not None and nxt[1] > indent:
                    raise YamlError(nxt[0], "bad indentation")
                continue
            nxt = self.peek()
            if nxt is not None and nxt[1] > indent:
                out[key] = self.parse_block(nxt[1])
            elif nxt is not None and nxt[1] == indent and (nxt[2] == "-" or nxt[2].startswith("- ")):
                out[key] = self.parse_seq(indent)
            else:
                out[key] = None


def load(text):
    lines = _tokenize(text)
    if not lines:
        return None
    p = _Parser(lines)
    value = p.parse_block(lines[0][1])
    if p.peek() is not None:
        raise YamlError(p.peek()[0], "bad indentation")
    return value


def load_file(path):
    return load(pathlib.Path(path).read_text(encoding="utf-8-sig"))
