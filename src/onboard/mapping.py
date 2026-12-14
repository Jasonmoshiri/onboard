"""The mapping file: a plain record of how each target field is filled, which runs again with no AI.

Columns are named by header, not position, so the next export may arrive with its
columns in another order. A field a person still needs to look at carries a
"review" note; `apply` won't run until every note is cleared, unless told to.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__
from .convert import Cell, convert, is_null, smart_case, split_name
from .files import Table
from .match import Match
from .schema import Schema


class MappingError(ValueError):
    pass


@dataclass
class Rule:
    field: str
    columns: list[str]
    how: str
    params: dict = field(default_factory=dict)
    score: float = 0.0
    evidence: list[str] = field(default_factory=list)
    review: str | None = None


@dataclass
class Mapping:
    schema: str
    source: str
    header: list[str]
    rules: list[Rule]
    ignored: list[str] = field(default_factory=list)
    onboard: str = __version__

    @classmethod
    def from_matches(cls, table: Table, schema: Schema, matches: list[Match], ignored: list[int]) -> "Mapping":
        rules = [Rule(m.field, [table.header[i] for i in m.columns], m.kind, m.params, round(m.score, 3),
                      m.evidence, m.review) for m in matches]
        return cls(schema.name, table.name, list(table.header), rules, [table.header[i] for i in ignored])

    def pending(self) -> list[Rule]:
        return [r for r in self.rules if r.review]

    def save(self, path: str | Path) -> None:
        data = asdict(self)
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Mapping":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            rules = [Rule(**r) for r in data["rules"]]
            return cls(data["schema"], data["source"], data["header"], rules, data.get("ignored", []),
                       data.get("onboard", __version__))
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise MappingError(f"{path}: not a mapping file written by onboard ({e})") from None


_PLACE = re.compile(r"^\s*(.+?),\s*([A-Za-z .]{2,20}?)\.?\s+(\d{5}(?:-\d{4})?)\s*$")


@dataclass
class Result:
    header: list[str]
    rows: list[list[str]]
    issues: list[dict]               # one per cell that couldn't be converted safely
    notes: Counter                   # fixes worth knowing about, counted
    flagged: list[set[str]]          # per row: fields a person should look at


def apply(mapping: Mapping, table: Table, schema: Schema, allow_review: bool = False) -> Result:
    pending = mapping.pending()
    if pending and not allow_review:
        names = ", ".join(r.field for r in pending)
        raise MappingError(f"{len(pending)} field(s) still need a person: {names}. Fix or accept them in the "
                           "mapping file (set \"review\" to null), or run with --allow-review")
    index = {h: i for i, h in enumerate(table.header)}
    missing = sorted({c for r in mapping.rules for c in r.columns if c not in index})
    if missing:
        raise MappingError(f"the export has no column named {', '.join(map(repr, missing))}; "
                           f"it has: {', '.join(table.header)}")
    rules = {r.field: r for r in mapping.rules}
    order = [f.name for f in schema.fields]
    unknown = [r.field for r in mapping.rules if r.field not in order]
    if unknown:
        raise MappingError(f"the mapping fills fields the schema doesn't have: {', '.join(unknown)}")
    # Country first: phone numbers, states and postal codes depend on it.
    country_field = next((f for f in schema.fields if f.type == "country"), None)
    out_rows: list[list[str]] = []
    issues: list[dict] = []
    notes: Counter = Counter()
    flagged: list[set[str]] = []
    seen: dict[str, dict[str, int]] = {f.name: {} for f in schema.fields if f.unique}

    for n, raw in enumerate(table.rows, 1):
        def col(name: str) -> str:
            i = index[name]
            return raw[i] if i < len(raw) else ""

        ctx: dict[str, str] = {}
        cells: dict[str, Cell] = {}
        if country_field and country_field.name in rules and rules[country_field.name].columns:
            c = _fill(rules[country_field.name], country_field, schema, col, ctx)
            cells[country_field.name] = c
            ctx["country"] = c.value
        for f in schema.fields:
            if f.name in cells:
                continue
            rule = rules.get(f.name)
            if rule is None or not rule.columns:
                cells[f.name] = Cell("", f"{f.name} is required but nothing fills it" if f.required else None)
                continue
            cells[f.name] = _fill(rule, f, schema, col, ctx)
        row_flags = set()
        for f in schema.fields:
            c = cells[f.name]
            rule = rules.get(f.name)
            if f.unique and c.value:
                first = seen[f.name].setdefault(c.value, n)
                if first != n:
                    c.issue = c.issue or f"{c.value!r} repeats row {first}"
            if c.issue:
                issues.append({"row": n, "field": f.name, "value": _raw(rule, col), "problem": c.issue})
                row_flags.add(f.name)
            elif rule is not None and rule.review:
                row_flags.add(f.name)
            if c.note:
                notes[f"{f.name}: {c.note}"] += 1
        flagged.append(row_flags)
        out_rows.append([cells[name].value for name in order])
    return Result(order, out_rows, issues, notes, flagged)


def _raw(rule: Rule | None, col) -> str:
    if rule is None or not rule.columns:
        return ""
    return " | ".join(col(c) for c in rule.columns)


def _fill(rule: Rule, f, schema: Schema, col, ctx: dict) -> Cell:
    if rule.how == "split_name":
        v = col(rule.columns[0])
        if is_null(v):
            return convert("", f, {}, schema, ctx)
        first, last, doubt = split_name(v)
        part = first if rule.params.get("part") == "first" else last
        if not part:
            return Cell("", f"{v!r}: {doubt or 'no ' + rule.params.get('part', '') + ' name'}")
        return Cell(part)
    if rule.how == "merge_name":
        parts = [smart_case(col(c)) for c in rule.columns if not is_null(col(c))]
        if not parts:
            return convert("", f, {}, schema, ctx)
        return Cell(" ".join(parts))
    if rule.how == "split_place":
        v = col(rule.columns[0])
        if is_null(v):
            return convert("", f, {}, schema, ctx)
        m = _PLACE.match(v)
        if not m:
            return Cell("", f"{v!r} isn't written as 'City, ST 12345'")
        part = {"city": m.group(1), "state": m.group(2), "postal": m.group(3)}[rule.params["part"]]
        return convert(part, f, {}, schema, ctx)
    return convert(col(rule.columns[0]), f, rule.params, schema, ctx)
