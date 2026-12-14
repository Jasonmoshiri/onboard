"""Twenty made-up exports with known answers, and the score onboard gets on them.

One clean customer table is rendered twenty ways, each the way a real export goes
wrong: renamed headers, names in one column, day-first dates, Excel day numbers,
phone numbers written every way, amounts with commas for decimals, status codes,
ticks for yes, extra columns, odd encodings. The header names used here are kept
in their own lists, apart from the matcher's word list, so the matcher isn't
graded on the words it was built around.

Every value ends in one of three places: right; flagged for a person (the import
said it wasn't sure); or wrong with no flag. The last is the number that matters,
because nobody looks at it.
"""

from __future__ import annotations

import csv
import io
import json
import random
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from .files import read_csv_text
from .mapping import Mapping, apply
from .match import propose
from .schema import Schema, parse_schema

SCHEMA = {
    "name": "crm-contacts",
    "country": "US",
    "currency": "USD",
    "fields": [
        {"name": "customer_id", "type": "id", "required": True, "unique": True},
        {"name": "first_name", "type": "first_name"},
        {"name": "last_name", "type": "last_name"},
        {"name": "email", "type": "email", "required": True},
        {"name": "phone", "type": "phone"},
        {"name": "birth_date", "type": "date", "min": "1900-01-01", "max": "2010-12-31", "aliases": ["born"]},
        {"name": "signup_date", "type": "date", "min": "2005-01-01", "max": "today",
         "aliases": ["customer since", "joined", "created"]},
        {"name": "city", "type": "city"},
        {"name": "state", "type": "us_state"},
        {"name": "postal_code", "type": "postal_code"},
        {"name": "country", "type": "country"},
        {"name": "lifetime_value", "type": "money", "aliases": ["total spend"]},
        {"name": "status", "type": "enum", "values": {
            "active": ["live", "current", "open"],
            "paused": ["on hold", "hold", "suspended"],
            "closed": ["cancelled", "canceled", "inactive", "churned"]}},
        {"name": "marketing_opt_in", "type": "boolean", "aliases": ["newsletter", "marketing consent"]},
    ],
}

FIRST = ["Ava", "Liam", "Noah", "Mia", "Olivia", "Ethan", "Sofia", "Lucas", "Amara", "Mateo", "Zara", "Owen",
         "Leila", "Ravi", "Hana", "Diego", "Nora", "Tariq", "Elena", "Kofi", "Ingrid", "Yusuf", "Chloe", "Arjun",
         "Mei", "Felix", "Priya", "Jonah", "Selin", "Marco", "Aisha", "Henrik", "Lucia", "Emeka", "Rosa", "Kai",
         "José", "Zoë", "Søren", "Inès", "Björn"]
LAST = ["Carter", "Nguyen", "Patel", "Garcia", "Okafor", "Kowalski", "Rossi", "Haddad", "Silva", "Bennett",
        "Ahmed", "Larsen", "Moreau", "Tanaka", "Fischer", "Novak", "Reyes", "Osei", "Brennan", "Duarte",
        "Lindqvist", "Mensah", "Petrov", "Alvarez", "Kim", "Shah", "Walsh", "Romero", "Bauer", "Quinn"]
CITIES_US = [("Springfield", "IL"), ("Riverton", "WY"), ("Fairview", "TN"), ("Georgetown", "TX"),
             ("Salem", "MA"), ("Madison", "WI"), ("Clinton", "NJ"), ("Franklin", "NH"), ("Arlington", "VA"),
             ("Ashland", "OR"), ("Burlington", "VT"), ("Dover", "DE"), ("Marion", "OH"), ("Oxford", "MS"),
             ("Milton", "PA"), ("Auburn", "CA"), ("Hudson", "NY"), ("Lexington", "KY"), ("Newport", "RI")]
STATE_NAMES = {"IL": "Illinois", "WY": "Wyoming", "TN": "Tennessee", "TX": "Texas", "MA": "Massachusetts",
               "WI": "Wisconsin", "NJ": "New Jersey", "NH": "New Hampshire", "VA": "Virginia", "OR": "Oregon",
               "VT": "Vermont", "DE": "Delaware", "OH": "Ohio", "MS": "Mississippi", "PA": "Pennsylvania",
               "CA": "California", "NY": "New York", "KY": "Kentucky", "RI": "Rhode Island"}
STATE_AP = {"IL": "Ill.", "TN": "Tenn.", "TX": "Tex.", "MA": "Mass.", "WI": "Wis.", "OR": "Ore.", "DE": "Del.",
            "MS": "Miss.", "PA": "Pa.", "CA": "Calif.", "KY": "Ky.", "VA": "Va.", "VT": "Vt.", "NJ": "N.J."}
ABROAD = [("CA", "Toronto", "ON", "M5V 2T6", "416"), ("CA", "Vancouver", "BC", "V6B 1A1", "604"),
          ("GB", "London", "", "SW1A 1AA", "20"), ("DE", "Berlin", "", "10115", "30")]
COUNTRY_NAMES = {"US": ["United States", "USA", "U.S.", "United States of America"], "CA": ["Canada"],
                 "GB": ["United Kingdom", "UK", "Great Britain"], "DE": ["Germany", "Deutschland"]}

# Header names for the test, kept apart from the matcher's own word list.
HEADERS = {
    "customer_id": ["Customer ID", "Cust #", "Client Number", "Account No", "Member ID", "Customer Ref", "CUSTOMER_NUMBER"],
    "first_name": ["First Name", "FirstName", "Given Name", "FNAME", "Forename"],
    "last_name": ["Last Name", "Surname", "LNAME", "Family Name"],
    "full_name": ["Name", "Customer Name", "Full Name", "Contact Name", "Client"],
    "email": ["Email", "E-mail Address", "EMAIL_ADDR", "Contact Email", "Mail"],
    "phone": ["Phone", "Phone Number", "Tel", "Mobile", "Contact No", "PHONE_1"],
    "birth_date": ["Date of Birth", "DOB", "Birthday", "Born", "Birth Dt"],
    "signup_date": ["Signup Date", "Customer Since", "Joined", "Created", "Registration Date", "Start Dt"],
    "city": ["City", "Town", "CITY_NAME"],
    "state": ["State", "St", "Province/State", "Region", "STATE_CODE"],
    "postal_code": ["Zip", "ZIP Code", "Postal Code", "Postcode", "Zip/Postal"],
    "country": ["Country", "Ctry", "Nation", "COUNTRY_NAME"],
    "lifetime_value": ["Lifetime Value", "LTV", "Total Spend", "Customer Value", "Total Sales"],
    "status": ["Status", "Account Status", "Stat", "Cust Status"],
    "marketing_opt_in": ["Opt In", "Newsletter", "Marketing Consent", "Subscribed", "Email OK"],
}
# A second set, written after the matcher was last changed and never used to tune it.
# The README reports its score as it first came out.
HELD_OUT = {
    "customer_id": ["Contact ID", "Record No.", "Customer Key", "Patron Number", "Subscriber ID"],
    "first_name": ["Given", "First Nm", "FIRST_NM", "Name (First)"],
    "last_name": ["Last Nm", "Family", "Name (Last)", "LAST_NM"],
    "full_name": ["Contact", "Customer Full Name", "Person"],
    "email": ["Email Address", "E-Mail", "EmailAddr", "Primary Email"],
    "phone": ["Phone #", "Telephone", "Cell", "Primary Phone", "Contact Phone"],
    "birth_date": ["Birth Date", "D.O.B.", "Date Born", "BirthDate"],
    "signup_date": ["Date Joined", "Member Since", "Created On", "Enrolled", "Account Opened"],
    "city": ["City/Town", "Locality", "Home City"],
    "state": ["State/Province", "Prov/State", "State Abbr", "Home State"],
    "postal_code": ["ZIP/Postal Code", "Post Code", "Zip5", "Postal"],
    "country": ["Country Code", "Country/Region", "Home Country"],
    "lifetime_value": ["Lifetime Spend", "Total Revenue", "CLV", "Value (USD)", "Spend to Date"],
    "status": ["Account State", "Membership Status", "Status Code", "Current Status"],
    "marketing_opt_in": ["Email Opt-In", "Marketing OK", "Opted In", "Promo Emails", "Newsletter Signup"],
}
FIELDS = [f["name"] for f in SCHEMA["fields"]]


def _ascii(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain if ch.isalnum())


def people(n: int, rng: random.Random) -> list[dict]:
    rows = []
    for k in range(n):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        if rng.random() < 0.05:
            last = rng.choice(["van der Berg", "O'Neill", "McAllister", "de la Cruz"])
        if rng.random() < 0.82:
            country = "US"
            city, state = rng.choice(CITIES_US)
            postal = f"{rng.randint(1000, 99950):05d}" if rng.random() < 0.85 else f"0{rng.randint(1000, 9999)}"
            phone = f"+1{rng.choice('23456789')}{rng.randint(10, 99)}555{rng.randint(100, 199):04d}"
        else:
            country, city, state, postal, area = rng.choice(ABROAD)
            if country in ("CA",):
                phone = f"+1{area}555{rng.randint(100, 199):04d}"
            elif country == "GB":
                phone = f"+44{area}7946{rng.randint(0, 999):04d}"[:13]
            else:
                phone = f"+49{area}{rng.randint(1000000, 9999999)}"
        birth = date(1940, 1, 1) + timedelta(days=rng.randint(0, 65 * 365))
        signup = date(2008, 1, 1) + timedelta(days=rng.randint(0, 17 * 365))
        value = round(rng.uniform(0, 25000) if rng.random() > 0.03 else -rng.uniform(5, 200), 2)
        rows.append({
            "customer_id": f"C-{10000 + k}",
            "first_name": first, "last_name": last,
            "email": f"{_ascii(first)}.{_ascii(last)}{k}@example.{rng.choice(['com', 'org', 'net'])}".lower(),
            "phone": phone if rng.random() > 0.06 else "",
            "birth_date": birth.isoformat() if rng.random() > 0.05 else "",
            "signup_date": signup.isoformat(),
            "city": city, "state": state, "postal_code": postal, "country": country,
            "lifetime_value": f"{value:.2f}",
            "status": rng.choices(["active", "paused", "closed"], [0.7, 0.15, 0.15])[0],
            "marketing_opt_in": rng.choice(["true", "false"]),
        })
    return rows


# ------------------------------------------------------------------ how each field gets written

def w_phone(p: dict, style: str, rng: random.Random) -> str:
    v = p["phone"]
    if not v:
        return ""
    if style == "plain" or not v.startswith("+1"):
        if v.startswith("+44") and style != "plain":
            return "0" + v[3:5] + " " + v[5:9] + " " + v[9:]
        return v
    d = v[2:]
    forms = [f"({d[:3]}) {d[3:6]}-{d[6:]}", f"{d[:3]}-{d[3:6]}-{d[6:]}", f"{d[:3]}.{d[3:6]}.{d[6:]}",
             f"+1 {d[:3]} {d[3:6]} {d[6:]}", d, f"1-{d[:3]}-{d[3:6]}-{d[6:]}"]
    out = rng.choice(forms)
    if style == "wild" and rng.random() < 0.08:
        out += f" x{rng.randint(10, 999)}"
    return out


def w_date(iso: str, fmt: str) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    if fmt == "excel":
        return str((d - date(1899, 12, 30)).days)
    return d.strftime(fmt)


def w_money(v: str, style: str, rng: random.Random) -> str:
    x = float(v)
    if style == "plain":
        return v
    if style == "signs":
        body = f"{abs(x):,.2f}"
        if x < 0:
            return f"(${body})" if rng.random() < 0.5 else f"-${body}"
        return rng.choice([f"${body}", f"USD {abs(x):.2f}".rstrip("0").rstrip("."), f"${body}"])
    if style == "eu":
        body = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return ("-" if x < 0 else "") + body
    return v


@dataclass
class Style:
    """One way an export goes wrong. Several can be laid on the same export."""
    name: str
    about: str
    writers: dict = field(default_factory=dict)     # field -> writer(person, rng) -> str
    truth: dict = field(default_factory=dict)       # field -> truth(person) -> str, when the style changes it
    drop: tuple = ()
    name_column: object = None                      # writer for one whole-name column
    place_column: object = None                     # writer for one "City, ST 12345" column
    extra: tuple = ()                               # (header, writer) columns that belong nowhere
    delimiter: str | None = None
    encoding: str | None = None
    upper: bool = False


def _ambiguous(p: dict) -> str:
    return p["signup_date"][:8] + f"{int(p['signup_date'][8:]) % 12 + 1:02d}"


def _place(p: dict) -> str:
    return f"{p['city']}, {p['state'] or p['country']} {p['postal_code']}"


STYLES: tuple[Style, ...] = (
    Style("renamed", "headers renamed, values clean"),
    Style("full-name", "first and last name in one column", drop=("first_name", "last_name"),
          name_column=lambda p, r: f"{p['first_name']} {p['last_name']}"),
    Style("last-comma-first", "'LAST, First' in one column", drop=("first_name", "last_name"),
          name_column=lambda p, r: f"{p['last_name'].upper()}, {p['first_name']}"),
    Style("us-dates", "month/day/year dates", {
        "birth_date": lambda p, r: w_date(p["birth_date"], "%m/%d/%Y"),
        "signup_date": lambda p, r: w_date(p["signup_date"], "%m/%d/%Y")}),
    Style("eu-export", "semicolons, day.month.year dates, comma decimals", {
        "birth_date": lambda p, r: w_date(p["birth_date"], "%d.%m.%Y"),
        "signup_date": lambda p, r: w_date(p["signup_date"], "%d.%m.%Y"),
        "lifetime_value": lambda p, r: w_money(p["lifetime_value"], "eu", r)}, delimiter=";"),
    Style("excel", "Excel day numbers for dates, ZIP codes that lost their leading zeros", {
        "birth_date": lambda p, r: w_date(p["birth_date"], "excel"),
        "signup_date": lambda p, r: w_date(p["signup_date"], "excel"),
        "postal_code": lambda p, r: p["postal_code"].lstrip("0") if p["country"] == "US" else p["postal_code"]}),
    Style("text-dates", "dates written out ('12 Mar 2021', 'Mar 12, 2021')", {
        "birth_date": lambda p, r: w_date(p["birth_date"], "%d %b %Y"),
        "signup_date": lambda p, r: w_date(p["signup_date"], "%b %d, %Y")}),
    Style("phones", "phone numbers in every format, some with extensions", {
        "phone": lambda p, r: w_phone(p, "wild", r)}),
    Style("money", "amounts with $, thousands commas, USD and (negatives)", {
        "lifetime_value": lambda p, r: w_money(p["lifetime_value"], "signs", r)}),
    Style("status-letters", "status as A / P / C", {"status": lambda p, r: p["status"][0].upper()}),
    Style("status-numbers", "status as 1 / 2 / 3 (no way to know which is which)", {
        "status": lambda p, r: str(["active", "paused", "closed"].index(p["status"]) + 1)}),
    Style("ticks", "opt-in as x or blank, status in words", {
        "marketing_opt_in": lambda p, r: "x" if p["marketing_opt_in"] == "true" else "",
        "status": lambda p, r: {"active": "Live", "paused": "On hold", "closed": "Cancelled"}[p["status"]]}),
    Style("yes-no", "opt-in as Y / N, countries by name", {
        "marketing_opt_in": lambda p, r: "Y" if p["marketing_opt_in"] == "true" else "N",
        "country": lambda p, r: r.choice(COUNTRY_NAMES[p["country"]])}),
    Style("state-names", "states written out or abbreviated ('Calif.')", {
        "state": lambda p, r: (r.choice([STATE_NAMES.get(p["state"], p["state"]), STATE_AP.get(p["state"], p["state"])])
                               if p["country"] == "US" else p["state"])}),
    Style("place", "'City, ST 12345' in one column", drop=("city", "state", "postal_code"),
          place_column=lambda p, r: _place(p)),
    Style("extra-columns", "extra columns: notes, a modified date, a row number, a sales rep", extra=(
        ("Internal Notes", lambda p, r: r.choice(["", "call back", "VIP", "prefers email", ""])),
        ("Last Modified", lambda p, r: w_date(p["signup_date"], "%Y-%m-%d")),
        ("Row", lambda p, r: str(r.randint(1, 99999))),
        ("Sales Rep", lambda p, r: r.choice(["Dana Whitfield", "Sam Ortiz", "Lee Park"])))),
    Style("caps", "CAPS headers and CAPS values", upper=True),
    Style("nulls", "N/A, -, NULL and blanks in optional fields", {
        "phone": lambda p, r: w_phone(p, "mixed", r) or r.choice(["N/A", "-", "NULL", ""]),
        "birth_date": lambda p, r: p["birth_date"] or r.choice(["N/A", "unknown", ""])}),
    Style("ambiguous-dates", "day/month/year signup dates where every day is 12 or under", {
        "signup_date": lambda p, r: w_date(_ambiguous(p), "%d/%m/%Y")}, truth={"signup_date": _ambiguous}),
    Style("cp1252", "Windows-1252 encoding, padded cells, two-digit years", {
        "first_name": lambda p, r: f"  {p['first_name']}\u00a0",
        "birth_date": lambda p, r: w_date(p["birth_date"], "%m/%d/%y")}, encoding="cp1252"),
)


@dataclass
class Export:
    name: str
    about: str
    columns: list[tuple[str, object]]         # header, writer(person) -> str
    truth: dict[str, list[str]]               # field -> header(s) that hold it
    values: dict = field(default_factory=dict)  # field -> truth(person) when a style changes the true value
    delimiter: str = ","
    encoding: str = "utf-8"


def build(chosen: list[Style], rng: random.Random, headers: dict | None = None) -> Export:
    """Lay one or more styles on the clean table. Later styles win where they touch the same field."""
    writers = {
        "customer_id": lambda p, r: p["customer_id"],
        "first_name": lambda p, r: p["first_name"],
        "last_name": lambda p, r: p["last_name"],
        "email": lambda p, r: p["email"],
        "phone": lambda p, r: w_phone(p, "mixed", r),
        "birth_date": lambda p, r: p["birth_date"],
        "signup_date": lambda p, r: p["signup_date"],
        "city": lambda p, r: p["city"],
        "state": lambda p, r: p["state"],
        "postal_code": lambda p, r: p["postal_code"],
        "country": lambda p, r: p["country"],
        "lifetime_value": lambda p, r: p["lifetime_value"],
        "status": lambda p, r: p["status"],
        "marketing_opt_in": lambda p, r: p["marketing_opt_in"],
    }
    values: dict = {}
    drop: set = set()
    name_column = place_column = None
    extra: list = []
    delimiter, encoding, upper = ",", "utf-8", False
    for s in chosen:
        writers.update(s.writers)
        for f in s.writers:
            values.pop(f, None)
        values.update(s.truth)
        drop.update(s.drop)
        name_column = s.name_column or name_column
        place_column = s.place_column or place_column
        extra.extend(s.extra)
        delimiter = s.delimiter or delimiter
        encoding = s.encoding or encoding
        upper = upper or s.upper

    names = headers or HEADERS

    def pick(f: str, taken: list[str]) -> str:
        options = [x for x in names[f] if x not in taken] or [f"{names[f][0]} 2"]
        return rng.choice(options)

    columns: list[tuple[str, object]] = []
    truth: dict[str, list[str]] = {}
    for f, w in writers.items():
        if f in drop:
            continue
        header = pick(f, [c[0] for c in columns])
        columns.append((header, w))
        truth[f] = [header]
    if name_column and {"first_name", "last_name"} <= drop:
        header = pick("full_name", [c[0] for c in columns])
        columns.insert(1, (header, name_column))
        truth["first_name"] = truth["last_name"] = [header]
    if place_column and {"city", "state", "postal_code"} <= drop:
        header = rng.choice(["City/State/Zip", "Location", "Address Line 2"])
        columns.insert(6, (header, place_column))
        truth["city"] = truth["state"] = truth["postal_code"] = [header]
    for header, w in extra:
        if header not in [c[0] for c in columns]:
            columns.insert(rng.randint(0, len(columns)), (header, w))
    if upper:
        columns = [(h.upper().replace(" ", "_"), (lambda w: lambda p, r: w(p, r).upper())(w)) for h, w in columns]
        truth = {f: [h.upper().replace(" ", "_") for h in hs] for f, hs in truth.items()}
    bound = [(h, (lambda w: lambda p: w(p, rng))(w)) for h, w in columns]
    # Label only the styles that took effect: one whose fields a later style rewrote is gone.
    live = []
    for i, s in enumerate(chosen):
        later = set().union(*[set(x.writers) for x in chosen[i + 1:]]) if i + 1 < len(chosen) else set()
        overridden = bool(s.writers) and set(s.writers) <= later and not (
            s.drop or s.name_column or s.place_column or s.extra or s.delimiter or s.encoding or s.upper)
        if not overridden:
            live.append(s)
    name = " + ".join(s.name for s in live)
    about = "; ".join(s.about for s in live)
    return Export(name, about, bound, truth, values, delimiter, encoding)


def styles(rng: random.Random, headers: dict | None = None) -> list[Export]:
    """The twenty single-problem exports."""
    return [build([s], rng, headers) for s in STYLES]


def mixed(rng: random.Random, count: int = 20, per: int = 3, headers: dict | None = None) -> list[Export]:
    """Exports with several problems at once, as real ones arrive."""
    pool = [s for s in STYLES if s.name != "renamed"]
    out = []
    for _ in range(count):
        chosen = rng.sample(pool, per)
        if {"full-name", "last-comma-first"} <= {s.name for s in chosen}:
            chosen = [s for s in chosen if s.name != "full-name"]
        out.append(build(chosen, rng, headers))
    return out


def truth_value(p: dict, f: str, ex: Export) -> str:
    if f in ex.values:
        return ex.values[f](p)
    return p[f]


def render(ex: Export, rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=ex.delimiter, lineterminator="\r\n")
    w.writerow([c[0] for c in ex.columns])
    for p in rows:
        w.writerow([c[1](p) for c in ex.columns])
    return buf.getvalue().encode(ex.encoding, errors="replace")


@dataclass
class Score:
    name: str
    about: str
    fields: int
    fields_right: int
    cells: int
    right: int
    flagged: int
    silent: int
    silent_case: int          # silent errors that are only a matter of letter case in a name
    review: list[str]
    wrong_fields: list[str]


def score_export(ex: Export, rows: list[dict], schema: Schema) -> tuple[Score, Mapping]:
    raw = render(ex, rows)
    text = raw.decode(ex.encoding)
    table = read_csv_text(text, f"{ex.name}.csv", ex.encoding)
    matches, ignored = propose(table, schema)
    mapping = Mapping.from_matches(table, schema, matches, ignored)
    result = apply(mapping, table, schema, allow_review=True)
    wrong_fields = [r.field for r in mapping.rules if sorted(r.columns) != sorted(ex.truth.get(r.field, []))]
    right = flagged = silent = silent_case = 0
    for p, out, flags in zip(rows, result.rows, result.flagged):
        for i, f in enumerate(result.header):
            want = truth_value(p, f, ex)
            got = out[i]
            if got == want:
                right += 1
            elif f in flags:
                flagged += 1
            else:
                silent += 1
                if got.casefold() == want.casefold():
                    silent_case += 1
    return Score(ex.name, ex.about, len(mapping.rules), len(mapping.rules) - len(wrong_fields),
                 len(rows) * len(result.header), right, flagged, silent, silent_case,
                 [r.field for r in mapping.pending()], wrong_fields), mapping


SETS = ("single", "mixed", "held-out")


def run(rows: int = 250, seed: int = 11, kind: str = "single") -> list[Score]:
    """single: one problem per export. mixed: three at once. held-out: three at once, with header
    names the matcher was never tuned on."""
    rng = random.Random(seed)
    schema = parse_schema(SCHEMA)
    if kind == "single":
        exports = styles(rng)
    elif kind == "mixed":
        exports = mixed(rng)
    else:
        exports = mixed(rng, headers=HELD_OUT)
    return [score_export(ex, people(rows, rng), schema)[0] for ex in exports]


def table_markdown(scores: list[Score]) -> str:
    lines = ["| Export | What's messy | Fields matched | Values right | Flagged for a person | Wrong, no flag |",
             "|---|---|---:|---:|---:|---:|"]
    for s in scores:
        lines.append(f"| {s.name} | {s.about} | {s.fields_right}/{s.fields} | {100 * s.right / s.cells:.1f}% | "
                     f"{100 * s.flagged / s.cells:.1f}% | {100 * s.silent / s.cells:.2f}% |")
    t = {k: sum(getattr(s, k) for s in scores) for k in ("fields", "fields_right", "cells", "right", "flagged",
                                                       "silent", "silent_case")}
    lines.append(f"| **all {len(scores)}** | | **{t['fields_right']}/{t['fields']}** | "
                 f"**{100 * t['right'] / t['cells']:.1f}%** | **{100 * t['flagged'] / t['cells']:.1f}%** | "
                 f"**{100 * t['silent'] / t['cells']:.2f}%** |")
    return "\n".join(lines) + "\n"


def xlsx_bytes(header: list[str], rows: list[list[str]]) -> bytes:
    """A minimal .xlsx with one sheet of text cells, written with the standard library."""
    import zipfile
    from xml.sax.saxutils import escape

    def col(i: int) -> str:
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    sheet_rows = []
    for n, row in enumerate([header, *rows], 1):
        cells = "".join(f'<c r="{col(i)}{n}" t="inlineStr"><is><t xml:space="preserve">{escape(v)}</t></is></c>'
                        for i, v in enumerate(row) if v != "")
        sheet_rows.append(f'<row r="{n}">{cells}</row>')
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'),
        "_rels/.rels": (f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pkg}">'
                        f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>'),
        "xl/workbook.xml": (f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{main}" xmlns:r="{rel}">'
                            '<sheets><sheet name="Customers" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": (f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{pkg}">'
                                       f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
                                       '</Relationships>'),
        "xl/worksheets/sheet1.xml": (f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{main}"><sheetData>'
                                     + "".join(sheet_rows) + "</sheetData></worksheet>"),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text)
    return buf.getvalue()


SAMPLES = {
    "export-crm.csv": ("full-name", "status-numbers", "money"),
    "export-eu.csv": ("eu-export", "place", "ticks"),
    "export-excel.xlsx": ("excel", "caps", "phones"),
}


def write_samples(folder, rows: int = 40, seed: int = 5) -> list[str]:
    """A few small exports for trying onboard by hand, and the sample schema."""
    from pathlib import Path
    rng = random.Random(seed)
    by_name = {s.name: s for s in STYLES}
    names = []
    for file, chosen in SAMPLES.items():
        ex = build([by_name[c] for c in chosen], rng)
        people_rows = people(rows, rng)
        path = Path(folder) / file
        if file.endswith(".xlsx"):
            path.write_bytes(xlsx_bytes([c[0] for c in ex.columns], [[c[1](p) for c in ex.columns] for p in people_rows]))
        else:
            path.write_bytes(render(ex, people_rows))
        names.append(path.name)
    (Path(folder) / "crm-contacts.json").write_text(json.dumps(SCHEMA, indent=2) + "\n", encoding="utf-8")
    return names
