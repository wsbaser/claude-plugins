"""Variable rows, derived variables and template rendering.

Variables are int, Decimal, str or bool (never float). Numbers are written
plainly (no exponent), the same way jsonio writes them.
"""
import ast
import itertools
import re
from decimal import Decimal, DivisionByZero, InvalidOperation, localcontext

from jsonio import _number


class TemplateError(ValueError):
    pass


_PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def _is_number(v):
    return isinstance(v, (int, Decimal)) and not isinstance(v, bool)


def _text(v):
    if isinstance(v, Decimal):
        return _number(v)
    return str(v)


def var_rows(source):
    """Grid product (YAML order) followed by explicit rows, with rateYear and derived applied.

    A row of the form {"vars": {...}, ...} contributes its "vars"; any other row is used as is.
    """
    rows = []
    grid = source.get("grid") or {}
    if grid:
        keys = list(grid)
        for combo in itertools.product(*(grid[k] for k in keys)):
            rows.append(dict(zip(keys, combo)))
    for row in source.get("rows") or []:
        rows.append(dict(row["vars"]) if isinstance(row.get("vars"), dict) else dict(row))
    derived = source.get("derived") or {}
    out = []
    for row in rows:
        if "rateYear" not in row and "rateYear" in source:
            row["rateYear"] = source["rateYear"]
        row = apply_derived(row, derived)
        if row not in out:
            out.append(row)
    return out


def _operand(name, vars_):
    if name not in vars_:
        raise TemplateError("unknown variable '%s'" % name)
    v = vars_[name]
    if isinstance(v, str):
        try:
            return Decimal(v)
        except InvalidOperation:
            raise TemplateError("variable '%s' is not numeric: %r" % (name, v))
    if not _is_number(v):
        raise TemplateError("variable '%s' is not numeric: %r" % (name, v))
    return Decimal(v)


def _eval(node, vars_, expr):
    if isinstance(node, ast.Expression):
        return _eval(node.body, vars_, expr)
    if isinstance(node, ast.Constant) and _is_number(node.value) or (
            isinstance(node, ast.Constant) and isinstance(node.value, float)):
        text = ast.get_source_segment(expr, node)
        try:
            return Decimal(text)
        except InvalidOperation:
            raise TemplateError("bad number %r in %r" % (text, expr))
    if isinstance(node, ast.Name):
        return _operand(node.id, vars_)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, vars_, expr)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        a = _eval(node.left, vars_, expr)
        b = _eval(node.right, vars_, expr)
        try:
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            return a / b
        except (DivisionByZero, InvalidOperation):
            raise TemplateError("division by zero in %r" % expr)
    raise TemplateError("unsupported expression %r" % expr)


def apply_derived(vars, derived):
    """Evaluate derived expressions in order; later ones see earlier ones. Returns a new dict."""
    out = dict(vars)
    for name, expr in (derived or {}).items():
        if not isinstance(expr, str):
            raise TemplateError("derived %r must be a string expression" % name)
        try:
            tree = ast.parse(expr.strip(), mode="eval")
        except SyntaxError:
            raise TemplateError("cannot parse %r" % expr)
        with localcontext() as ctx:
            ctx.prec = 60
            value = _eval(tree, out, expr.strip())
            value = value.normalize()
        out[name] = int(value) if value == value.to_integral_value() else value
    return out


def _lookup(name, vars_):
    if name not in vars_:
        raise TemplateError("unknown variable '%s'" % name)
    return vars_[name]


def render(template, vars):
    if isinstance(template, dict):
        return {k: render(v, vars) for k, v in template.items()}
    if isinstance(template, list):
        return [render(v, vars) for v in template]
    if isinstance(template, str):
        m = _PLACEHOLDER.fullmatch(template)
        if m:
            return _lookup(m.group(1), vars)
        return _PLACEHOLDER.sub(lambda mm: _text(_lookup(mm.group(1), vars)), template)
    return template


def render_form(form, vars, decimal_separator="."):
    """Render a form to strings. Numeric values get decimal_separator; text is left alone.

    Bools use plain str() ("True"/"False"): no known form needs them, so no mapping is invented.
    """
    out = {}
    for key, value in render(form, vars).items():
        text = _text(value)
        if _is_number(value) and decimal_separator != ".":
            text = text.replace(".", decimal_separator)
        out[key] = text
    return out
