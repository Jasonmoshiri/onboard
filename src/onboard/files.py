"""Read an export as a table of strings: CSV in any common shape, Excel .xlsx, or JSON Lines.

Nothing to install. Excel files are read straight from their XML with the standard
library; dates stored by Excel come through as serial numbers, which the date
converter understands.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET


class ReadError(ValueError):
    pass


@dataclass
class Table:
    name: str
    header: list[str]
    rows: list[list[str]]
    encoding: str = "utf-8"
    delimiter: str = ","

    def column(self, i: int) -> list[str]:
        return [r[i] if i < len(r) else "" for r in self.rows]


def _decode(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def _clean(cell: str) -> str:
    return cell.replace(" ", " ").replace("​", "").strip()


def read_csv_text(text: str, name: str = "export.csv", encoding: str = "utf-8") -> Table:
    lines = text.splitlines()
    sample = "\n".join(lines[:50])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in ",;\t|"}
        delimiter = max(counts, key=counts.get)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [[_clean(c) for c in row] for row in reader]
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        raise ReadError(f"{name}: empty")
    header = rows[0]
    width = max(len(r) for r in rows)
    header += [f"column {i + 1}" for i in range(len(header), width)]
    header = [h or f"column {i + 1}" for i, h in enumerate(header)]
    body = [r + [""] * (width - len(r)) for r in rows[1:]]
    return Table(name, header, body, encoding, delimiter)


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "pr": "http://schemas.openxmlformats.org/package/2006/relationships"}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path: Path, sheet: str | None = None) -> Table:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ReadError(f"{path.name}: not a valid .xlsx file") from None
    with z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        sheets = book.findall("m:sheets/m:sheet", _NS)
        if not sheets:
            raise ReadError(f"{path.name}: no sheets")
        chosen = sheets[0]
        if sheet is not None:
            match = [s for s in sheets if s.get("name") == sheet]
            if not match:
                raise ReadError(f"{path.name}: no sheet named {sheet!r}")
            chosen = match[0]
        rid = chosen.get(f"{{{_NS['r']}}}id")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels.findall("pr:Relationship", _NS) if r.get("Id") == rid)
        target = target.lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        root = ET.fromstring(z.read(target))
    rows: list[list[str]] = []
    for row in root.iter(f"{{{_NS['m']}}}row"):
        cells: dict[int, str] = {}
        for c in row.findall("m:c", _NS):
            kind = c.get("t")
            v = c.find("m:v", _NS)
            if kind == "s" and v is not None:
                text = shared[int(v.text)]
            elif kind == "inlineStr":
                text = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
            elif kind == "b" and v is not None:
                text = "TRUE" if v.text == "1" else "FALSE"
            else:
                text = v.text if v is not None and v.text is not None else ""
                if re.fullmatch(r"-?\d+\.0", text):
                    text = text[:-2]
            cells[_col_index(c.get("r"))] = _clean(text)
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
    rows = [r for r in rows if any(r)]
    if not rows:
        raise ReadError(f"{path.name}: the sheet is empty")
    width = max(len(r) for r in rows)
    header = rows[0] + [""] * (width - len(rows[0]))
    header = [h or f"column {i + 1}" for i, h in enumerate(header)]
    return Table(path.name, header, [r + [""] * (width - len(r)) for r in rows[1:]], "xlsx", "")


def read_table(path: str | Path, sheet: str | None = None) -> Table:
    p = Path(path)
    if not p.is_file():
        raise ReadError(f"{p}: no such file")
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        return read_xlsx(p, sheet)
    text, encoding = _decode(p.read_bytes())
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        records = []
        for n, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as e:
                    raise ReadError(f"{p.name} line {n}: {e.msg}") from None
                if not isinstance(obj, dict):
                    raise ReadError(f"{p.name} line {n}: expected an object")
                records.append(obj)
        header = list(dict.fromkeys(k for r in records for k in r))
        rows = [[_clean("" if r.get(h) is None else str(r.get(h))) for h in header] for r in records]
        return Table(p.name, header, rows, encoding, "")
    return read_csv_text(text, p.name, encoding)


def write_csv(path: str | Path, header: list[str], rows: list[list[str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
