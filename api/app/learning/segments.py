"""Segments: a WHERE clause over the table, evaluated in plain code (SPEC 12 steps 3 and 4).

The clause grammar is small on purpose, so a model's text can be checked and nothing runs as SQL:
`column op literal` with op `=`, `<>`, `!=`, `IN (..)`, `NOT IN (..)`, `IS NULL`, `IS NOT NULL`, joined by AND and OR
with parentheses, at most four conditions. Anything else does not parse and the segment is ignored. SQL null rules
apply: `col <> 'x'` is false when the column is empty.

The date rule: a segment starts on the day of the earliest input from which every judged input of the segment is bad
(unworked, or failed a step), with `WATCH_MIN` inputs or more after it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.constants import WATCH_MIN
from app.schemas import CutCondition

MAX_ATOMS = 4
MAX_VALUES = 60  # a column with more distinct values (ids, addresses) is a key, not a slice

_TOKEN = re.compile(
    r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>-?\d+(?:\.\d+)?)|(?P<op><>|!=|=|\(|\)|,)|(?P<word>[A-Za-z_][A-Za-z_0-9]*))"
)


class SegmentError(ValueError):
    pass


@dataclass(frozen=True)
class Atom:
    column: str
    op: str  # '=', '<>', 'in', 'not in', 'null', 'not null'
    values: tuple[Any, ...] = ()


@dataclass(frozen=True)
class Node:
    kind: str  # 'and', 'or' or 'atom'
    items: tuple[Any, ...] = ()
    atom: Atom | None = None


def _tokens(text: str) -> list[tuple[str, str]]:
    out, i = [], 0
    text = text.strip()
    while i < len(text):
        m = _TOKEN.match(text, i)
        if not m or m.end() == i:
            raise SegmentError(f"cannot read the clause near {text[i : i + 12]!r}")
        i = m.end()
        kind = m.lastgroup or ""
        val = m.group(kind)
        out.append((kind, val.upper() if kind == "word" else val))
    return out


def _lit(kind: str, val: str) -> Any:
    if kind == "str":
        return val[1:-1].replace("''", "'")
    if kind == "num":
        return float(val) if "." in val else int(val)
    if kind == "word" and val in ("TRUE", "FALSE"):
        return 1 if val == "TRUE" else 0
    raise SegmentError(f"expected a value, got {val!r}")


class _Parser:
    def __init__(self, text: str, columns: set[str]):
        self.raw = text
        self.toks = _tokens(text)
        # keep the original case of column names
        self.words = re.findall(
            r"[A-Za-z_][A-Za-z_0-9]*|'(?:[^']|'')*'|-?\d+(?:\.\d+)?|<>|!=|=|\(|\)|,", text
        )
        self.i = 0
        self.columns = columns
        self.atoms = 0

    def peek(self) -> tuple[str, str] | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self) -> tuple[str, str]:
        t = self.toks[self.i]
        self.i += 1
        return t

    def word(self, w: str) -> bool:
        t = self.peek()
        if t and t[0] == "word" and t[1] == w:
            self.i += 1
            return True
        return False

    def expr(self) -> Node:
        items = [self.term()]
        while self.word("OR"):
            items.append(self.term())
        return items[0] if len(items) == 1 else Node("or", tuple(items))

    def term(self) -> Node:
        items = [self.factor()]
        while self.word("AND"):
            items.append(self.factor())
        return items[0] if len(items) == 1 else Node("and", tuple(items))

    def factor(self) -> Node:
        t = self.peek()
        if t and t[1] == "(":
            self.i += 1
            n = self.expr()
            if not (self.peek() and self.peek()[1] == ")"):  # type: ignore[index]
                raise SegmentError("missing )")
            self.i += 1
            return n
        return Node("atom", atom=self.atom())

    def atom(self) -> Atom:
        t = self.peek()
        if not t or t[0] != "word":
            raise SegmentError("expected a column name")
        col = self.words[self.i]
        self.i += 1
        if col not in self.columns:
            raise SegmentError(f"column {col!r} is not allowed")
        self.atoms += 1
        if self.atoms > MAX_ATOMS:
            raise SegmentError(f"more than {MAX_ATOMS} conditions")
        if self.word("IS"):
            neg = self.word("NOT")
            if not self.word("NULL"):
                raise SegmentError("expected NULL")
            return Atom(col, "not null" if neg else "null")
        neg = self.word("NOT")
        if self.word("IN"):
            if not (self.peek() and self.peek()[1] == "("):  # type: ignore[index]
                raise SegmentError("expected (")
            self.i += 1
            vals = []
            while True:
                k, v = self.take()
                vals.append(_lit(k, self.words[self.i - 1] if k == "str" else v))
                nxt = self.take()
                if nxt[1] == ")":
                    break
                if nxt[1] != ",":
                    raise SegmentError("expected , or )")
            return Atom(col, "not in" if neg else "in", tuple(vals))
        if neg:
            raise SegmentError("expected IN after NOT")
        k, op = self.take()
        if op not in ("=", "<>", "!="):
            raise SegmentError(f"operator {op!r} is not allowed")
        k, v = self.take()
        return Atom(col, "=" if op == "=" else "<>", (_lit(k, self.words[self.i - 1] if k == "str" else v),))


def parse(text: str, columns: set[str]) -> Node:
    p = _Parser(text, columns)
    n = p.expr()
    if p.peek() is not None:
        raise SegmentError("unexpected text after the clause")
    return n


def _eq(a: Any, b: Any) -> bool:
    if a is None:
        return False
    if isinstance(b, (int, float)) and not isinstance(a, str):
        return float(a) == float(b)
    return str(a) == str(b)


def _atom_true(a: Atom, row: dict) -> bool:
    v = row.get(a.column)
    if a.op == "null":
        return v is None
    if a.op == "not null":
        return v is not None
    if v is None:  # SQL: a comparison with an empty value is not true
        return False
    if a.op == "=":
        return _eq(v, a.values[0])
    if a.op == "<>":
        return not _eq(v, a.values[0])
    hit = any(_eq(v, x) for x in a.values)
    return hit if a.op == "in" else not hit


def matches(n: Node, row: dict) -> bool:
    if n.kind == "atom":
        return _atom_true(n.atom, row)  # type: ignore[arg-type]
    if n.kind == "and":
        return all(matches(x, row) for x in n.items)
    return any(matches(x, row) for x in n.items)


def compile_where(text: str, columns: set[str]) -> Callable[[dict], bool]:
    n = parse(text, columns)
    return lambda row: matches(n, row)


# ---------------------------------------------------------------- text
def _name(col: str) -> str:
    return col.replace("_", " ")


def _val(v: Any) -> str:
    return str(v)


def _atom_text(a: Atom) -> str:
    c = _name(a.column)
    if a.op == "null":
        return f"{c} is not set"
    if a.op == "not null":
        return f"{c} is set"
    if a.op == "=":
        return f"{c} is {_val(a.values[0])}"
    if a.op == "<>":
        return f"{c} is not {_val(a.values[0])}"
    vs = " or ".join(_val(v) for v in a.values)
    return f"{c} is {vs}" if a.op == "in" else f"{c} is none of {vs}"


def text_of(n: Node) -> str:
    if n.kind == "atom":
        return _atom_text(n.atom)  # type: ignore[arg-type]
    if n.kind == "and":
        return "; ".join(text_of(x) for x in n.items)
    return " or ".join(f"({text_of(x)})" if x.kind == "and" else text_of(x) for x in n.items)


def conditions_of(n: Node) -> list[CutCondition]:
    """One condition per top-level AND factor: the first column it names, and the rest as words."""
    factors = n.items if n.kind == "and" else (n,)
    out = []
    for f in factors:
        cols = _columns_of(f)
        out.append(CutCondition(dimension=cols[0], value=_factor_value(f)))
    return out


def _columns_of(n: Node) -> list[str]:
    if n.kind == "atom":
        return [n.atom.column]  # type: ignore[union-attr]
    return [c for x in n.items for c in _columns_of(x)]


def _factor_value(n: Node) -> str:
    if n.kind == "atom":
        a = n.atom
        assert a is not None
        if a.op == "null":
            return "not set"
        if a.op == "not null":
            return "set"
        vs = ", ".join(_val(v) for v in a.values)
        return {"=": vs, "<>": f"not {vs}", "in": vs, "not in": f"not {vs}"}[a.op]
    return " or ".join(f"{_name(c)} {_factor_value(x)}" for x in n.items for c in _columns_of(x)[:1])


def clause_key(text: str) -> str:
    """Normal form of a clause, so the same segment written twice is listed once."""
    return re.sub(r"\s+", " ", text.strip()).lower()


# ---------------------------------------------------------------- dates and scan
def bad_sales(r: dict) -> bool:
    return r["outcome"] == "unworked"


def bad_step(r: dict) -> bool:
    return r["step_failed"] is not None


@dataclass(frozen=True)
class Target:
    name: str  # 'sales' or 'step'
    base: Callable[[dict], bool]  # inputs the target judges
    bad: Callable[[dict], bool]  # inputs that count against the segment


SALES = Target(
    "sales", lambda r: r["outcome"] in ("worked", "unworked") and r["step_failed"] is None, bad_sales
)
STEP = Target("step", lambda r: r["outcome"] != "excluded", bad_step)
TARGETS = {"sales": SALES, "step": STEP}


@dataclass
class Measure:
    start: str  # YYYY-MM-DD
    start_at: Any
    n_after: int
    bad_after: int
    share_before: float | None
    n_before: int
    first_bad_id: str | None = None


def best_start(sel: list[dict], target: Target, minn: int = WATCH_MIN, purity: float = 1.0) -> Measure | None:
    """`sel`: the segment's inputs (already limited to the target's base), oldest first. The earliest input from which
    the bad share of everything after it stays at `purity` or more, with `minn` inputs or more after it."""
    n = bad = 0
    best: tuple[int, int, int] | None = None
    for i in range(len(sel) - 1, -1, -1):
        n += 1
        bad += target.bad(sel[i])
        if n >= minn and bad / n >= purity:
            best = (i, n, bad)
    if best is None:
        return None
    i, n, bad = best
    before = sel[:i]
    return Measure(
        start=str(sel[i]["ts"])[:10],
        start_at=sel[i]["ts"],
        n_after=n,
        bad_after=bad,
        share_before=round(sum(target.bad(r) for r in before) / len(before), 2) if before else None,
        n_before=len(before),
        first_bad_id=next((r["item_id"] for r in sel[i:] if target.bad(r)), None),
    )


def scan(rows: list[dict], target: Target, columns: list[str]) -> list[dict]:
    """One line per value of every allowed column that is entirely bad from some date on (SPEC 12 step 3)."""
    base = [r for r in rows if target.base(r)]
    out = []
    for c in columns:
        groups: dict[Any, list[dict]] = defaultdict(list)
        for r in base:
            groups[r.get(c)].append(r)
        if len(groups) > MAX_VALUES or len(groups) < 2:
            continue
        for v, xs in groups.items():
            m = best_start(xs, target)
            if m:
                lit = "NULL" if v is None else repr(v) if isinstance(v, str) else str(v)
                clause = f"{c} IS NULL" if v is None else f"{c} = {lit}"
                out.append({"column": c, "value": v, "clause": clause, "measure": m})
    out.sort(key=lambda x: (-x["measure"].bad_after, x["clause"]))
    return out


def scan_text(lines: list[dict], k: int = 40) -> str:
    def pct(x):
        return "n/a" if x is None else f"{x:.0%}"

    return "\n".join(
        f"{ln['clause']}: from {ln['measure'].start}, {ln['measure'].n_after} inputs; before that "
        f"{ln['measure'].n_before} inputs ({pct(ln['measure'].share_before)} bad)"
        for ln in lines[:k]
    )
