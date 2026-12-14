"""The review sheet: what was matched and why, what a person should look at, and what failed."""

from __future__ import annotations

from collections import Counter, defaultdict

from .mapping import Mapping, Result


def _cell(x: object) -> str:
    return str(x).replace("|", "\\|").replace("\n", " ")


HOW = {"split_name": "split from a whole name", "merge_name": "first + last joined",
       "split_place": "split from 'City, ST 12345'"}


def review_markdown(mapping: Mapping, result: Result | None, rows: int) -> str:
    pending = mapping.pending()
    out = [f"# Import review: {mapping.source} → {mapping.schema}", ""]
    if pending:
        out += [f"**{len(pending)} of {len(mapping.rules)} fields need a person.** Everything else was matched "
                "with clear evidence. Fix or accept each flagged field in the mapping file (set `review` to null), "
                "then run `onboard apply` again; it uses no AI.", ""]
    else:
        out += [f"**All {len(mapping.rules)} fields matched with clear evidence.** `onboard apply` can run as is.", ""]

    out += ["## Fields", "", "| Field | From | How | Score | Needs a person |", "|---|---|---|---:|---|"]
    for r in mapping.rules:
        src = " + ".join(f"`{_cell(c)}`" for c in r.columns) or "–"
        how = HOW.get(r.how, r.how.replace("_", " "))
        out.append(f"| {_cell(r.field)} | {src} | {how} | {r.score:.2f} | {_cell(r.review) if r.review else ''} |")
    out.append("")
    if mapping.ignored:
        out += ["Columns not used: " + ", ".join(f"`{_cell(c)}`" for c in mapping.ignored), ""]

    out += ["## Evidence", ""]
    for r in mapping.rules:
        if r.evidence:
            out.append(f"- **{_cell(r.field)}**: " + "; ".join(_cell(e) for e in r.evidence))
    out.append("")

    if result is not None:
        flagged_rows = sum(bool(f) for f in result.flagged)
        out += ["## Values", "",
                f"{rows:,} rows converted. {len(result.issues):,} value(s) couldn't be converted safely and were "
                f"left empty for a person; {flagged_rows:,} row(s) have something to look at.", ""]
        by_field: dict[str, list[dict]] = defaultdict(list)
        for i in result.issues:
            by_field[i["field"]].append(i)
        if by_field:
            out += ["| Field | Problems | Examples |", "|---|---:|---|"]
            for name, items in sorted(by_field.items(), key=lambda kv: -len(kv[1])):
                ex = "; ".join(f"row {i['row']}: {_cell(i['problem'])}" for i in items[:3])
                out.append(f"| {_cell(name)} | {len(items):,} | {ex} |")
            out.append("")
        if result.notes:
            out += ["Fixed along the way:", ""]
            out += [f"- {_cell(k)}: {v:,} row(s)" for k, v in Counter(result.notes).most_common()]
            out.append("")
    return "\n".join(out) + "\n"
