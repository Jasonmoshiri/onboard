"""Match the export's columns to the target's fields, with the evidence for each match.

Two kinds of evidence, combined per pair of (column, field):
  name   what the header says, after expanding abbreviations (DOB, Cust #, Tel)
  values whether the column's values read as that field's kind (dates, phones, codes)

For kinds that values alone can recognise (an email column looks like emails),
values count for more; for plain text the header has to carry it. Pairs are then
chosen one to one, best first. Afterwards, three shapes the one-to-one step can't
see are checked: one name column for first and last name (split), first and last
columns for one full-name field (merge), and "City, ST 12345" in one column (split).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .convert import KINDS, Detected, present, split_name
from .files import Table
from .schema import Field, Schema
from .tables import HEADER_WORDS, TYPE_WORDS

SAMPLE = 400
MIN_SCORE = 0.42
SURE = 0.62
MARGIN = 0.08


def words(header: str) -> list[str]:
    h = re.sub(r"([a-z])([A-Z])", r"\1 \2", header)
    h = h.replace("#", " # ").replace("&", " and ")
    raw = [w for w in re.split(r"[^a-z0-9#\u00c0-\uffff]+", h.casefold()) if w]
    out: list[str] = []
    for w in raw:
        out.extend(HEADER_WORDS.get(w, w).split())
    return out


ID_WORDS = {"id", "number", "reference", "key", "code", "#", "identifier"}


def name_score(header: str, f: Field) -> float:
    h = words(header)
    if not h:
        return 0.0
    if f.type == "id":  # "Customer No", "Client Ref" and "Customer #" all name an id
        h = ["id" if w in ID_WORDS else w for w in h]
    hs = " ".join(h)
    best = 0.0
    for alias in (f.name, *f.aliases):
        a = words(alias)
        if f.type == "id":
            a = ["id" if w in ID_WORDS else w for w in a]
        if not a:
            continue
        as_ = " ".join(a)
        if hs == as_:
            return 1.0
        overlap = len(set(h) & set(a)) / len(set(h) | set(a))
        ratio = SequenceMatcher(None, hs, as_).ratio()
        contained = 0.85 if (f" {as_} " in f" {hs} " or f" {hs} " in f" {as_} ") else 0.0
        best = max(best, overlap, ratio * 0.9, contained)
    hints = TYPE_WORDS.get(f.type, ())
    if any(f" {w} " in f" {hs} " for w in hints):
        best = max(best, 0.55)
    return best


@dataclass
class Candidate:
    column: int
    field: str
    score: float
    name: float
    values: float
    detected: Detected


@dataclass
class Match:
    field: str
    columns: list[int]
    kind: str                       # the field's type, or "split_name", "merge_name", "split_place"
    score: float
    params: dict = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    review: str | None = None       # why a person should look; None when it's sure


def _combine(name: float, value: float, distinctive: bool, kind: str = "") -> float:
    if kind == "enum" and name >= 0.8:
        # The header says "Status" but the codes are unknown (1, 2, 3): match it and ask
        # a person what the codes mean, rather than leave the field empty.
        return max(0.45 * name + 0.55 * value, 0.5 * name + 0.1)
    if distinctive:
        if value < 0.5:
            return min(name, value) * 0.5
        return 0.45 * name + 0.55 * value
    return 0.75 * name + 0.25 * value


def candidates(table: Table, schema: Schema) -> list[Candidate]:
    cols = [table.column(i)[:SAMPLE] for i in range(len(table.header))]
    out = []
    for i, header in enumerate(table.header):
        values = cols[i]
        if not present(values):
            continue
        for f in schema.fields:
            detect, _, distinctive = KINDS[f.type]
            d = detect(values, f, schema)
            n = name_score(header, f)
            out.append(Candidate(i, f.name, _combine(n, d.score, distinctive, f.type), n, d.score, d))
    return out


KIND_WORDS = {"enum": "one of the allowed values", "us_state": "US states", "id": "ids (all different)",
              "boolean": "yes or no", "money": "amounts", "date": "dates", "phone": "phone numbers",
              "email": "email addresses", "country": "countries", "postal_code": "postal codes",
              "first_name": "first names", "last_name": "last names", "full_name": "whole names", "city": "place names",
              "decimal": "numbers", "integer": "whole numbers", "string": "text"}


def _evidence(table: Table, c: Candidate, f: Field) -> list[str]:
    what = KIND_WORDS.get(f.type, f.type)
    verb = "are" if f.type == "enum" else "read as"
    return [f"header {table.header[c.column]!r} vs {f.name!r}: {c.name:.2f}", f"{c.values:.0%} of values {verb} {what}"]


_PLACE = re.compile(r"^\s*(.+?),\s*([A-Za-z .]{2,20}?)\.?\s+(\d{5}(?:-\d{4})?)\s*$")


def propose(table: Table, schema: Schema) -> tuple[list[Match], list[int]]:
    cands = candidates(table, schema)
    by_field: dict[str, list[Candidate]] = {}
    for c in cands:
        by_field.setdefault(c.field, []).append(c)
    for lst in by_field.values():
        lst.sort(key=lambda c: -c.score)

    used_cols: set[int] = set()
    matched: dict[str, Match] = {}
    for c in sorted(cands, key=lambda c: -c.score):
        if c.score < MIN_SCORE or c.field in matched or c.column in used_cols:
            continue
        f = schema.get(c.field)
        rivals = [r for r in by_field[c.field] if r.column != c.column and r.column not in used_cols]
        margin = c.score - (rivals[0].score if rivals else 0.0)
        review = None
        if c.score < SURE:
            review = f"weak match (score {c.score:.2f})"
        elif rivals and margin < MARGIN:
            review = (f"{table.header[rivals[0].column]!r} fits almost as well "
                      f"({rivals[0].score:.2f} against {c.score:.2f})")
        if c.detected.doubt:
            review = c.detected.doubt if review is None else f"{review}; {c.detected.doubt}"
        matched[c.field] = Match(c.field, [c.column], f.type, c.score, dict(c.detected.params),
                                 _evidence(table, c, f), review)
        used_cols.add(c.column)

    _composites(table, schema, matched, used_cols, by_field)

    matches = []
    for f in schema.fields:
        if f.name in matched:
            matches.append(matched[f.name])
        else:
            matches.append(Match(f.name, [], f.type, 0.0, {}, [],
                                 "no column matched" + (" and the field is required" if f.required else "")))
    ignored = [i for i in range(len(table.header)) if i not in used_cols]
    return matches, ignored


def _release(matched: dict[str, Match], used: set[int], name: str) -> None:
    m = matched.pop(name, None)
    if m:
        used.difference_update(m.columns)


def _composites(table: Table, schema: Schema, matched: dict[str, Match], used: set[int],
                by_field: dict[str, list[Candidate]]) -> None:
    first = next(iter(schema.has("first_name")), None)
    last = next(iter(schema.has("last_name")), None)
    full = next(iter(schema.has("full_name")), None)

    def column_sample(i: int) -> list[str]:
        return present(table.column(i)[:SAMPLE])

    def two_word_share(i: int) -> float:
        vals = column_sample(i)
        return sum(bool(re.search(r"\S[ ,]+\S", v)) and not re.search(r"\d|@", v) for v in vals) / max(len(vals), 1)

    # One name column, first and last fields: split it.
    if first and last:
        weak = [n for n in (first.name, last.name) if n not in matched or matched[n].score < SURE]
        if weak:
            best = None
            for i, h in enumerate(table.header):
                share = two_word_share(i)
                if share < 0.7:
                    continue
                hw = set(words(h))
                if not hw & {"name", "customer", "contact", "client", "person", "full"} or hw & {"first", "last", "city", "company", "street", "address"}:
                    continue
                if any(m.columns == [i] and m.score >= SURE for k, m in matched.items() if k not in (first.name, last.name)):
                    continue
                if best is None or share > best[1]:
                    best = (i, share)
            if best:
                i = best[0]
                for n in (first.name, last.name):
                    _release(matched, used, n)
                for k in [k for k, m in matched.items() if i in m.columns]:
                    _release(matched, used, k)
                comma = sum("," in v for v in column_sample(i)) / max(len(column_sample(i)), 1)
                order = "last, first" if comma > 0.5 else "first last"
                one_word = sum(split_name(v)[2] is not None for v in column_sample(i))
                review = f"{one_word} name(s) have only one word" if one_word else None
                ev = [f"{table.header[i]!r} holds whole names ({best[1]:.0%} have two or more words, written {order})"]
                for n, part in ((first.name, "first"), (last.name, "last")):
                    matched[n] = Match(n, [i], "split_name", 0.8, {"part": part}, ev, review)
                used.add(i)

    # First and last columns, one full-name field: join them.
    if full and (full.name not in matched or matched[full.name].score < SURE):
        fcol = lcol = None
        for i, h in enumerate(table.header):
            hw = set(words(h))
            if i in used and not (full.name in matched and i in matched[full.name].columns):
                continue
            if hw & {"first", "given", "forename"}:
                fcol = i if fcol is None else fcol
            elif hw & {"last", "surname", "family"}:
                lcol = i if lcol is None else lcol
        if fcol is not None and lcol is not None:
            _release(matched, used, full.name)
            matched[full.name] = Match(full.name, [fcol, lcol], "merge_name", 0.8, {},
                                       [f"{table.header[fcol]!r} + {table.header[lcol]!r} joined as one name"])
            used.update((fcol, lcol))

    # "City, ST 12345" in one column.
    city = next(iter(schema.has("city")), None)
    state = next(iter(schema.has("us_state")), None)
    postal = next(iter(schema.has("postal_code")), None)
    targets = [f for f in (city, state, postal) if f]
    if targets and any(f.name not in matched or matched[f.name].score < SURE for f in targets):
        for i in range(len(table.header)):
            vals = column_sample(i)
            if not vals:
                continue
            share = sum(bool(_PLACE.match(v)) for v in vals) / len(vals)
            if share < 0.7:
                continue
            for f in targets:
                _release(matched, used, f.name)
            for k in [k for k, m in matched.items() if i in m.columns]:
                _release(matched, used, k)
            ev = [f"{table.header[i]!r} holds 'City, ST 12345' ({share:.0%} of values)"]
            part = {"city": "city", "us_state": "state", "postal_code": "postal"}
            for f in targets:
                matched[f.name] = Match(f.name, [i], "split_place", 0.8, {"part": part[f.type]}, ev,
                                        None if share > 0.95 else f"{1 - share:.0%} of values aren't in that shape")
            used.add(i)
            break
