"""Token language shared by every template engine (PPTX, DOCX, XLSX, PDF).

    {{project.name}}                 scalar, dotted path into the data context
    {{project.end_date|date}}        filters: date, date:%d %b, currency, pct, upper, lower, title,
                                     default:N/A, rag (G -> Green), num, join
    {{risks[].title}}                list column: the table row / paragraph holding it repeats per item
    {{accomplishments}}              a list value alone in a paragraph becomes one bullet per item
    {{image:org_logo}}               shape is swapped for an image of the same size and position
    shape named  chart:rag_mix       chart data is replaced, styling kept
    slide notes  repeat: projects as p   the slide is cloned once per item ({{p.name}})
    slide notes  if: risks           the slide is dropped when the value is empty / false
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any, Callable, Iterable, Optional

TOKEN_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
LIST_TOKEN_RE = re.compile(r"\{\{\s*([A-Za-z_][\w.]*)\[\]\.?([\w.]*)\s*(?:\|[^{}]*)?\}\}")

RAG_WORD = {"G": "Green", "A": "Amber", "R": "Red", "B": "Blue", "C": "Complete"}
RAG_HEX = {"G": "2E9E5B", "A": "F2A900", "R": "D64545", "B": "2F6DB5", "C": "7A869A"}


class Missing:
    """Sentinel so the fill report can list unresolved tokens."""


MISSING = Missing()


def lookup(ctx: Any, path: str) -> Any:
    cur = ctx
    for part in path.split("."):
        if part == "":
            continue
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
                continue
            return MISSING
        if isinstance(cur, (list, tuple)) and part.isdigit():
            idx = int(part)
            if idx < len(cur):
                cur = cur[idx]
                continue
            return MISSING
        if hasattr(cur, part):
            cur = getattr(cur, part)
            continue
        return MISSING
    return cur


def _fmt_date(v: Any, fmt: str = "%d %b %Y") -> str:
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime(fmt)
    if isinstance(v, str) and v:
        try:
            return dt.date.fromisoformat(v[:10]).strftime(fmt)
        except ValueError:
            return v
    return "" if v is None else str(v)


def _fmt_currency(v: Any, sym: str = "$") -> str:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(n) >= 1_000_000:
        return f"{sym}{n / 1_000_000:,.2f}M"
    if abs(n) >= 1_000:
        return f"{sym}{n / 1_000:,.1f}K"
    return f"{sym}{n:,.0f}"


def apply_filters(value: Any, filters: list[str]) -> Any:
    for f in filters:
        name, _, arg = f.partition(":")
        name = name.strip()
        if name == "default":
            if value is MISSING or value in (None, "", []):
                value = arg
        elif value is MISSING:
            continue
        elif name == "date":
            value = _fmt_date(value, arg or "%d %b %Y")
        elif name == "currency":
            value = _fmt_currency(value, arg or "$")
        elif name == "pct":
            try:
                value = f"{float(value):.0f}%"
            except (TypeError, ValueError):
                pass
        elif name == "num":
            try:
                value = f"{float(value):,.{int(arg or 0)}f}"
            except (TypeError, ValueError):
                pass
        elif name == "upper":
            value = str(value).upper()
        elif name == "lower":
            value = str(value).lower()
        elif name == "title":
            value = str(value).title()
        elif name == "rag":
            value = RAG_WORD.get(str(value).upper()[:1], str(value))
        elif name == "join":
            sep = arg or ", "
            value = sep.join(str(x) for x in value) if isinstance(value, (list, tuple)) else value
    return value


def to_text(value: Any) -> str:
    if value is MISSING or value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    if isinstance(value, (dt.date, dt.datetime)):
        return _fmt_date(value)
    if isinstance(value, (list, tuple)):
        return "\n".join(to_text(v) for v in value)
    return str(value)


class Resolver:
    """Resolves tokens against a context and records what was used / missing."""

    def __init__(self, ctx: dict):
        self.ctx = ctx
        self.used: set[str] = set()
        self.missing: set[str] = set()

    def raw(self, expr: str, scope: Optional[dict] = None) -> Any:
        path, *filters = [p.strip() for p in expr.split("|")]
        if path.startswith("image:"):
            return MISSING
        value = MISSING
        if scope:
            value = lookup(scope, path)
        if value is MISSING:
            value = lookup(self.ctx, path)
        value = apply_filters(value, filters)
        if value is MISSING:
            self.missing.add(path)
        else:
            self.used.add(path)
        return value

    def text(self, expr: str, scope: Optional[dict] = None) -> str:
        return to_text(self.raw(expr, scope))

    def sub(self, text: str, scope: Optional[dict] = None) -> str:
        return TOKEN_RE.sub(lambda m: self.text(m.group(1), scope), text)

    def report(self) -> dict:
        return {"used": sorted(self.used), "missing": sorted(self.missing - self.used)}


def find_tokens(text: str) -> list[str]:
    return [m.group(1).strip() for m in TOKEN_RE.finditer(text or "")]


def list_token_name(text: str) -> Optional[str]:
    """`{{risks[].title}}` -> 'risks' (first list referenced in the text)."""
    m = LIST_TOKEN_RE.search(text or "")
    return m.group(1) if m else None


def bind_list_tokens(text: str, list_name: str, alias: str = "__item") -> str:
    """Rewrite `{{risks[].title}}` to `{{__item.title}}` for per-row resolution."""
    pattern = re.compile(r"\{\{\s*" + re.escape(list_name) + r"\[\]\.?")
    return pattern.sub("{{" + alias + ".", text).replace(alias + ".}}", alias + "}}").replace(alias + ". ", alias + " ")


# --------------------------------------------------------------- run-safe replacement
def replace_in_runs(runs: list, resolve: Callable[[str], str]) -> bool:
    """Replace tokens across a paragraph's runs WITHOUT losing formatting.

    PowerPoint / Word routinely split "{{project.name}}" over 2-5 runs
    (spell-check, edits, autocorrect).  We locate tokens in the concatenated
    text, write the value into the run where the token *starts* (so it keeps
    that run's font, size, colour) and trim the consumed characters from the
    following runs.  Returns True if anything changed.
    """
    texts = [r.text or "" for r in runs]
    full = "".join(texts)
    if "{{" not in full:
        return False
    matches = list(TOKEN_RE.finditer(full))
    if not matches:
        return False
    starts, pos = [], 0
    for t in texts:
        starts.append(pos)
        pos += len(t)

    lengths = [len(t) for t in texts]

    def run_at(offset: int) -> int:
        for idx, (st, ln) in enumerate(zip(starts, lengths)):
            if st <= offset < st + ln:
                return idx
        return len(texts) - 1

    for m in reversed(matches):
        s, e = m.start(), m.end()
        repl = resolve(m.group(1))
        i, j = run_at(s), run_at(e - 1)
        ti, tj = texts[i], texts[j]
        if i == j:
            texts[i] = ti[: s - starts[i]] + repl + ti[e - starts[i]:]
        else:
            texts[i] = ti[: s - starts[i]] + repl
            for k in range(i + 1, j):
                texts[k] = ""
            texts[j] = tj[e - starts[j]:]
    for r, t in zip(runs, texts):
        if (r.text or "") != t:
            r.text = t
    return True


def iter_unique(items: Iterable[str]) -> list[str]:
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
