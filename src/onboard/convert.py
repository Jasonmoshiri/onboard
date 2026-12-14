"""Turn messy values into the target's format, and say when a value can't be trusted.

Each kind of field has two steps. `detect` looks at a whole column and settles how
it's written (which date order, which decimal mark, what the codes mean), with a
score for how well the column fits. `convert` then turns one value into the
target's form and returns an issue instead of guessing when it can't.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .schema import Field, Schema
from .tables import (CALLING, COUNTRIES, NAME_PARTICLES, NAME_SUFFIXES, NAME_TITLES, NULLS, US_STATES)


@dataclass
class Cell:
    value: str
    issue: str | None = None   # couldn't convert safely: a person should look
    note: str | None = None    # converted, with a fix worth knowing about


@dataclass
class Detected:
    score: float                       # share of non-empty values this kind can read, 0..1
    params: dict = field(default_factory=dict)
    doubt: str | None = None           # the column reads, but one choice couldn't be settled from the data


def is_null(v: str) -> bool:
    return v.strip().casefold() in NULLS


def _key(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.casefold()).strip()


def present(values: list[str]) -> list[str]:
    return [v for v in values if not is_null(v)]


# ------------------------------------------------------------------ dates

DATE_FORMATS = (
    ("%Y-%m-%d", None), ("%Y/%m/%d", None), ("%Y%m%d", None), ("%Y-%m-%dT%H:%M:%S", None),
    ("%Y-%m-%d %H:%M:%S", None), ("%Y-%m-%d %H:%M", None),
    ("%m/%d/%Y", "MDY"), ("%d/%m/%Y", "DMY"), ("%m-%d-%Y", "MDY"), ("%d-%m-%Y", "DMY"),
    ("%d.%m.%Y", "DMY"), ("%m.%d.%Y", "MDY"), ("%m/%d/%y", "MDY"), ("%d/%m/%y", "DMY"),
    ("%d.%m.%y", "DMY"), ("%m/%d/%Y %H:%M", "MDY"), ("%d/%m/%Y %H:%M", "DMY"),
    ("%d %b %Y", None), ("%d %B %Y", None), ("%b %d %Y", None), ("%B %d %Y", None), ("%d-%b-%Y", None),
    ("%d-%b-%y", None), ("%b %d, %Y", None), ("%B %d, %Y", None), ("%a, %d %b %Y", None),
)
EXCEL = "excel"
_EXCEL_EPOCH = date(1899, 12, 30)


def _parse_date(v: str, fmt: str) -> date | None:
    v = v.strip()
    if fmt == EXCEL:
        if not re.fullmatch(r"\d{4,5}(\.\d+)?", v):
            return None
        n = float(v)
        if not 1 <= n < 80000:
            return None
        return _EXCEL_EPOCH + timedelta(days=int(n))
    d = None
    for candidate in (v, re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", v))):
        try:
            d = datetime.strptime(candidate, fmt).date()
            break
        except ValueError:
            continue
    if d is None:
        return None
    if "%y" in fmt and d.year > date.today().year:
        # Two-digit years: Python reads 45 as 2045; a past century is the likelier meaning.
        try:
            d = d.replace(year=d.year - 100)
        except ValueError:  # 29 February in a year that isn't a leap year
            d = d.replace(year=d.year - 100, day=28)
    return d


def _in_range(d: date, f: Field) -> bool:
    if f.min and d < date.fromisoformat(f.min):
        return False
    if f.max and d > (date.today() if f.max == "today" else date.fromisoformat(f.max)):
        return False
    return True


def detect_date(values: list[str], f: Field, schema: Schema) -> Detected:
    vals = present(values)
    if not vals:
        return Detected(0.0)
    results = []
    for fmt, order in DATE_FORMATS + ((EXCEL, None),):
        parsed = [_parse_date(v, fmt) for v in vals]
        ok = [d for d in parsed if d is not None]
        if not ok:
            continue
        inside = sum(_in_range(d, f) for d in ok)
        results.append((inside / len(vals), len(ok) / len(vals), fmt, order))
    if not results:
        return Detected(0.0)
    results.sort(key=lambda r: (r[0], r[1]), reverse=True)
    best = results[0]
    # Excel serials look like plain numbers; only accept them when nothing else reads.
    if best[2] == EXCEL and any(r[2] != EXCEL and r[1] > 0.5 for r in results):
        best = next(r for r in results if r[2] != EXCEL)
    doubt = None
    if best[3] in ("MDY", "DMY"):
        mirror = best[2].replace("%m", "%M").replace("%d", "%m").replace("%M", "%d")
        twin = next((r for r in results if r[2] == mirror), None)
        if twin and twin[0] >= best[0] - 1e-9:
            preferred = schema.date_order or ("MDY" if schema.country == "US" else "DMY")
            if twin[3] == preferred:
                best = twin
            doubt = (f"day and month can't be told apart: no value has a part over 12, so "
                     f"{'month/day' if best[3] == 'MDY' else 'day/month'} was assumed")
    params = {"format": best[2]}
    if best[2] == EXCEL:
        params["note"] = "Excel serial day numbers"
    return Detected(best[0], params, doubt)


def convert_date(v: str, p: dict, f: Field, schema: Schema, row: dict) -> Cell:
    d = _parse_date(v, p["format"])
    if d is None:
        for fmt, _ in DATE_FORMATS:  # a stray value written another way
            d = _parse_date(v, fmt)
            if d is not None:
                if not _in_range(d, f):
                    return Cell("", f"{v!r} is a date outside the allowed range")
                return Cell(d.isoformat(), f"{v!r} is written differently from the rest of the column; read as {d}")
        return Cell("", f"{v!r} is not a date")
    if not _in_range(d, f):
        return Cell("", f"{v!r} reads as {d}, outside the allowed range")
    return Cell(d.isoformat())


# ------------------------------------------------------------------ phone

_EXT = re.compile(r"\s*(?:x|ext\.?|extension|#)\s*(\d{1,6})\s*$", re.I)


def detect_phone(values: list[str], f: Field, schema: Schema) -> Detected:
    vals = present(values)
    if not vals:
        return Detected(0.0)
    good = 0
    for v in vals:
        body = _EXT.sub("", v)
        if re.fullmatch(r"[\d\s()+.\-/]+", body) and 7 <= len(re.sub(r"\D", "", body)) <= 15 and len(set(re.sub(r"\D", "", body))) > 2:
            good += 1
    return Detected(good / len(vals))


def convert_phone(v: str, p: dict, f: Field, schema: Schema, row: dict) -> Cell:
    note = None
    m = _EXT.search(v)
    if m:
        note = f"extension {m.group(1)} dropped"
        v = v[:m.start()]
    plus = v.strip().startswith("+") or v.strip().startswith("00")
    digits = re.sub(r"\D", "", v)
    if v.strip().startswith("00"):
        digits = digits[2:]
    if not re.fullmatch(r"[\d\s()+.\-/]+", v.strip()) or not digits:
        return Cell("", f"{v!r} is not a phone number")
    if plus:
        if not 8 <= len(digits) <= 15:
            return Cell("", f"{v!r} has the wrong number of digits")
        return Cell("+" + digits, note=note)
    country = row.get("country") or schema.country
    code = CALLING.get(country, CALLING.get(schema.country, "1"))
    if code == "1":
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
            return Cell("", f"{v!r} is not a valid North American number")
        return Cell("+1" + digits, note=note)
    digits = digits.lstrip("0")
    if not 6 <= len(digits) <= 13:
        return Cell("", f"{v!r} has the wrong number of digits")
    return Cell(f"+{code}{digits}", note=note)


# ------------------------------------------------------------------ money and numbers

_CURRENCY = {"$": "USD", "us$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
             "c$": "CAD", "cad": "CAD", "a$": "AUD", "aud": "AUD", "¥": "JPY", "jpy": "JPY", "chf": "CHF"}
_CUR_RE = re.compile(r"(us\$|c\$|a\$|\$|€|£|¥|usd|eur|gbp|cad|aud|jpy|chf)", re.I)


def _decimal_mark(vals: list[str]) -> str:
    comma = dot = 0
    for v in vals:
        s = re.sub(r"[^\d.,]", "", v)
        if "," in s and "." in s:
            if s.rfind(",") > s.rfind("."):
                comma += 1
            else:
                dot += 1
        elif "," in s and re.search(r",\d{1,2}$", s):
            comma += 1
        elif "." in s and (re.search(r"\.\d{1,2}$", s) or s.count(".") == 1 and not re.search(r"\.\d{3}$", s)):
            dot += 1
    return "," if comma > dot else "."


def _number(v: str, mark: str) -> tuple[Decimal | None, str | None]:
    s = v.strip()
    cur = None
    m = _CUR_RE.search(s)
    if m:
        cur = _CURRENCY[m.group(1).casefold()]
        s = _CUR_RE.sub("", s)
    neg = False
    s = s.strip()
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("-"):
        neg, s = True, s[1:]
    s = s.replace(" ", "").replace("'", "")
    if mark == ",":
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", s):
        return None, cur
    try:
        x = Decimal(s)
    except InvalidOperation:
        return None, cur
    return (-x if neg else x), cur


def detect_money(values: list[str], f: Field, schema: Schema) -> Detected:
    vals = present(values)
    if not vals:
        return Detected(0.0)
    mark = _decimal_mark(vals)
    ok = 0
    currencies = set()
    for v in vals:
        x, cur = _number(v, mark)
        if x is not None:
            ok += 1
            if cur:
                currencies.add(cur)
    score = ok / len(vals)
    if f.type in ("integer", "decimal"):
        return Detected(score, {"mark": mark})
    doubt = None
    if currencies - {schema.currency}:
        doubt = f"amounts are in {', '.join(sorted(currencies))}; the target is {schema.currency} and onboard doesn't convert currencies"
    # Plain numbers fit a money field, but a currency sign or two decimals is stronger evidence.
    signs = sum(bool(_CUR_RE.search(v)) or bool(re.search(r"[.,]\d{2}\)?-?$", v.strip())) for v in vals) / len(vals)
    return Detected(score * (0.7 + 0.3 * signs), {"mark": mark}, doubt)


def convert_money(v: str, p: dict, f: Field, schema: Schema, row: dict) -> Cell:
    x, cur = _number(v, p.get("mark", "."))
    if x is None:
        return Cell("", f"{v!r} is not an amount")
    if f.type == "integer":
        if x != x.to_integral_value():
            return Cell("", f"{v!r} is not a whole number")
        return Cell(str(int(x)))
    if f.type == "decimal":
        return Cell(format(x.normalize(), "f") if x != 0 else "0")
    if cur and cur != schema.currency:
        return Cell("", f"{v!r} is in {cur}, not {schema.currency}")
    return Cell(f"{x.quantize(Decimal('0.01'))}")


# ------------------------------------------------------------------ yes / no

_TRUE = {"y", "yes", "true", "t", "1", "x", "✓", "✔", "on", "opted in", "opt in", "subscribed", "si", "ja", "oui"}
_FALSE = {"n", "no", "false", "f", "0", "off", "opted out", "opt out", "unsubscribed", "nein", "non"}


def detect_boolean(values: list[str], f: Field, schema: Schema) -> Detected:
    keys = [_key(v) for v in values]
    filled = [k for k in keys if k]
    if not filled:
        return Detected(0.0)
    known = sum(k in _TRUE or k in _FALSE for k in filled) / len(filled)
    distinct = set(filled)
    if len(distinct) > 6:
        known *= 0.5
    # A column of ticks and blanks: blank means no.
    blank_false = bool(filled) and len(filled) < len(keys) and all(k in _TRUE for k in distinct)
    return Detected(known, {"blank": "false" if blank_false else "empty"})


def convert_boolean(v: str, p: dict, f: Field, schema: Schema, row: dict) -> Cell:
    k = _key(v)
    if k in _TRUE:
        return Cell("true")
    if k in _FALSE:
        return Cell("false")
    return Cell("", f"{v!r} is not yes or no")


# ------------------------------------------------------------------ codes

def _enum_lookup(f: Field) -> dict[str, str]:
    table: dict[str, str] = {}
    for canon, syns in f.values.items():
        for s in (canon, *syns):
            table[_key(s)] = canon
    return table


def detect_enum(values: list[str], f: Field, schema: Schema) -> Detected:
    vals = present(values)
    if not vals:
        return Detected(0.0)
    table = _enum_lookup(f)
    canon = list(f.values)
    mapping: dict[str, str] = {}
    unknown: dict[str, int] = {}
    for v in vals:
        k = _key(v)
        if k in mapping or k in unknown:
            if k in unknown:
                unknown[k] += 1
            continue
        if k in table:
            mapping[k] = table[k]
            continue
        starts = [c for c in canon if _key(c).startswith(k)] if k else []
        if len(starts) == 1:
            mapping[k] = starts[0]
        else:
            unknown[k] = 1
    total = len(vals)
    bad = sum(n for k, n in unknown.items())
    distinct = len(mapping) + len(unknown)
    score = (total - bad) / total
    if distinct > 3 * max(len(canon), 1) + 5:
        score *= 0.3  # far more distinct values than codes: probably free text
    doubt = None
    if unknown:
        shown = ", ".join(repr(k) for k in sorted(unknown, key=lambda k: -unknown[k])[:5])
        doubt = f"{len(unknown)} value(s) not recognised ({shown}); add them to the map"
    return Detected(score, {"map": mapping, "unknown": sorted(unknown)}, doubt)


def convert_enum(v: str, p: dict, f: Field, schema: Schema, row: dict) -> Cell:
    k = _key(v)
    m = p.get("map", {})
    if k in m and m[k]:
        return Cell(m[k])
    table = _enum_lookup(f)
    if k in table:
        return Cell(table[k])
    return Cell("", f"{v!r} is not one of: {', '.join(f.values)}")


def _lookup(table: dict[str, tuple[str, ...]]) -> dict[str, str]:
    out = {}
    for code, names in table.items():
        out[code.casefold()] = code
        for n in names:
            out[_key(n)] = code
    return out


_COUNTRY = _lookup(COUNTRIES)
_STATE = _lookup(US_STATES)
_STATE.update({" ".join(code.casefold()): code for code in US_STATES})  # written with dots: N.J., D.C.


def _code_detect(values: list[str], table: dict[str, str]) -> Detected:
    vals = present(values)
    if not vals:
        return Detected(0.0)
    return Detected(sum(_key(v) in table for v in vals) / len(vals))


def detect_country(values, f, schema):
    return _code_detect(values, _COUNTRY)


def convert_country(v, p, f, schema, row):
    code = _COUNTRY.get(_key(v))
    return Cell(code) if code else Cell("", f"{v!r} is not a country onboard knows")


def detect_state(values, f, schema):
    return _code_detect(values, _STATE)


def convert_state(v, p, f, schema, row):
    if row.get("country") not in (None, "", "US"):
        return Cell(v.strip())  # a region outside the US: kept as written
    code = _STATE.get(_key(v))
    return Cell(code) if code else Cell("", f"{v!r} is not a US state")


# ------------------------------------------------------------------ postal codes, email

def detect_postal(values, f, schema):
    vals = present(values)
    if not vals:
        return Detected(0.0)
    ok = sum(bool(re.fullmatch(r"\d{3,5}(-\d{4})?|[A-Za-z0-9]{2,4}\s?[A-Za-z0-9]{3}", v.strip())) for v in vals)
    return Detected(ok / len(vals) * 0.9)


def convert_postal(v, p, f, schema, row):
    s = v.strip().upper()
    country = row.get("country") or schema.country
    if country == "US":
        m = re.fullmatch(r"(\d{3,5})(?:-?(\d{4}))?", s)
        if not m:
            return Cell("", f"{v!r} is not a US ZIP code")
        five = m.group(1).zfill(5)
        note = "leading zeros restored" if len(m.group(1)) < 5 else None
        return Cell(five + (f"-{m.group(2)}" if m.group(2) else ""), note=note)
    return Cell(re.sub(r"\s+", " ", s))


_EMAIL = re.compile(r"[A-Za-z0-9._%+'\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def detect_email(values, f, schema):
    vals = present(values)
    if not vals:
        return Detected(0.0)
    return Detected(sum(bool(_EMAIL.fullmatch(v.strip().strip("<>"))) for v in vals) / len(vals))


def convert_email(v, p, f, schema, row):
    s = v.strip().strip("<>").replace("mailto:", "")
    if not _EMAIL.fullmatch(s):
        return Cell("", f"{v!r} is not an email address")
    return Cell(s.casefold())


# ------------------------------------------------------------------ names and text

def smart_case(text: str) -> str:
    """Fix ALL CAPS or all-lower names; leave mixed case as the person wrote it."""
    t = re.sub(r"\s+", " ", text.strip())
    if not t or (not t.isupper() and not t.islower()):
        return t
    out = []
    for i, word in enumerate(t.split(" ")):
        low = word.lower()
        if i > 0 and low in NAME_PARTICLES:
            out.append(low)
            continue
        parts = re.split(r"([-'])", low)
        fixed = "".join(p.capitalize() if p not in "-'" else p for p in parts)
        if re.match(r"mc[a-z]", low):
            fixed = "Mc" + fixed[2:].capitalize()
        out.append(fixed)
    return " ".join(out)


def split_name(text: str) -> tuple[str, str, str | None]:
    """(first, last, doubt) from 'First Last', 'Last, First' or with titles and particles."""
    t = re.sub(r"\s+", " ", text.strip())
    if "," in t:
        last, _, first = t.partition(",")
        first_words = [w for w in first.split() if w.strip(".").casefold() not in NAME_TITLES | NAME_SUFFIXES]
        return smart_case(" ".join(first_words)), smart_case(last), None
    words = [w for w in t.split() if w.strip(".").casefold() not in NAME_TITLES | NAME_SUFFIXES]
    if len(words) == 1:
        return smart_case(words[0]), "", "only one name given"
    if not words:
        return "", "", "no name"
    i = len(words) - 1
    while i > 1 and words[i - 1].casefold() in NAME_PARTICLES:
        i -= 1
    return smart_case(" ".join(words[:i])), smart_case(" ".join(words[i:])), None


def _wordy(values: list[str]) -> list[str]:
    return [v for v in present(values) if re.fullmatch(r"[^\d@]{1,60}", v)]


def detect_name_part(values, f, schema):
    vals = present(values)
    if not vals:
        return Detected(0.0)
    single = sum(bool(re.fullmatch(r"[^\W\d_][\w'.\-]*( [^\W\d_][\w'.\-]*)?", v.strip())) for v in vals)
    return Detected(single / len(vals) * 0.8)


def detect_full_name(values, f, schema):
    vals = present(values)
    if not vals:
        return Detected(0.0)
    two = sum(bool(re.fullmatch(r"[^\W\d_][\w'.\-]*(,? [^\W\d_][\w'.\-]*)+|[^\W\d_][\w'.\-]*, ?[^\W\d_][\w'.\- ]*", v.strip()))
              for v in vals)
    return Detected(two / len(vals) * 0.85)


def convert_name(v, p, f, schema, row):
    return Cell(smart_case(v))


def detect_text(values, f, schema):
    vals = present(values)
    if not vals:
        return Detected(0.0)
    if f.type == "city":
        return Detected(len(_wordy(vals)) / len(vals) * 0.6)
    if f.type == "id":
        distinct = len(set(vals)) / len(vals)
        return Detected(0.5 + 0.4 * distinct if distinct > 0.95 else 0.2)
    return Detected(0.4)


def convert_text(v, p, f, schema, row):
    s = re.sub(r"\s+", " ", v.strip())
    if f.type == "city":
        return Cell(smart_case(s))
    return Cell(s)


def detect_number(values, f, schema):
    return detect_money(values, f, schema)


KINDS = {
    "date": (detect_date, convert_date, True),
    "phone": (detect_phone, convert_phone, True),
    "money": (detect_money, convert_money, True),
    "decimal": (detect_number, convert_money, True),
    "integer": (detect_number, convert_money, True),
    "boolean": (detect_boolean, convert_boolean, True),
    "enum": (detect_enum, convert_enum, True),
    "country": (detect_country, convert_country, True),
    "us_state": (detect_state, convert_state, True),
    "postal_code": (detect_postal, convert_postal, True),
    "email": (detect_email, convert_email, True),
    "first_name": (detect_name_part, convert_name, False),
    "last_name": (detect_name_part, convert_name, False),
    "full_name": (detect_full_name, convert_name, False),
    "city": (detect_text, convert_text, False),
    "id": (detect_text, convert_text, False),
    "string": (detect_text, convert_text, False),
}
"""type -> (detect, convert, distinctive): distinctive kinds can be recognised by their values alone."""


def convert(value: str, f: Field, params: dict, schema: Schema, row: dict) -> Cell:
    if is_null(value):
        if f.type == "boolean" and params.get("blank") == "false":
            return Cell("false")
        return Cell("", f"{f.name} is required but empty" if f.required else None)
    return KINDS[f.type][1](value, params, f, schema, row)
