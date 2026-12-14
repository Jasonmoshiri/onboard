"""onboard command line: propose, apply, bench, samples."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .ai import ModelError
from .files import ReadError, read_table, write_csv
from .mapping import Mapping, MappingError, apply
from .match import propose
from .review import review_markdown
from .schema import SchemaError, load_schema


def cmd_propose(a: argparse.Namespace) -> int:
    schema = load_schema(a.schema)
    table = read_table(a.export, a.sheet)
    matches, ignored = propose(table, schema)
    if a.model:
        from .ai import merge, suggest
        tips = suggest(table, schema, matches, base_url=a.base_url, model=a.model, samples=a.samples)
        changed = merge(table, schema, matches, tips, a.model)
        print(f"{a.model} looked at {len(tips)} field(s) in doubt and moved {changed}")
    mapping = Mapping.from_matches(table, schema, matches, ignored)
    mapping.save(a.out)
    preview = apply(mapping, table, schema, allow_review=True)
    Path(a.review).write_text(review_markdown(mapping, preview, len(table.rows)), encoding="utf-8")
    pending = mapping.pending()
    sure = len(mapping.rules) - len(pending)
    print(f"{table.name}: {len(table.rows):,} rows, {len(table.header)} columns -> {schema.name}: "
          f"{sure} of {len(mapping.rules)} fields matched with clear evidence")
    for r in mapping.rules:
        src = " + ".join(r.columns) or "-"
        mark = "  ?" if r.review else "   "
        print(f"{mark} {r.field:22s} <- {src}" + (f"   ({r.review})" if r.review else ""))
    if mapping.ignored:
        print(f"    not used: {', '.join(mapping.ignored)}")
    print(f"{len(preview.issues):,} value(s) couldn't be converted safely")
    print(f"wrote {a.out} and {a.review}")
    if pending:
        print(f"next: fix or accept the {len(pending)} field(s) marked ? in {a.out} (set \"review\" to null), "
              f"then run: onboard apply {a.out} {a.export} --schema {a.schema}")
    return 0


def cmd_apply(a: argparse.Namespace) -> int:
    schema = load_schema(a.schema)
    mapping = Mapping.load(a.mapping)
    table = read_table(a.export, a.sheet)
    result = apply(mapping, table, schema, allow_review=a.allow_review)
    write_csv(a.out, result.header, result.rows)
    if a.rejects and result.issues:
        write_csv(a.rejects, ["row", "field", "value", "problem"],
                  [[str(i["row"]), i["field"], i["value"], i["problem"]] for i in result.issues])
    flagged = sum(bool(f) for f in result.flagged)
    print(f"wrote {len(result.rows):,} rows to {a.out}; {len(result.issues):,} value(s) left empty for a person "
          f"in {flagged:,} row(s)" + (f", listed in {a.rejects}" if a.rejects and result.issues else ""))
    for note, n in result.notes.most_common(5):
        print(f"  fixed: {note} ({n:,})")
    return 0 if not result.issues or not a.strict else 3


def cmd_bench(a: argparse.Namespace) -> int:
    from .bench import SETS, run, table_markdown
    kinds = SETS if a.set == "all" else (a.set,)
    titles = {"single": "One problem per export", "mixed": "Three problems per export",
              "held-out": "Three problems per export, header names never used to tune the matcher"}
    parts = []
    for kind in kinds:
        scores = run(rows=a.rows, seed=a.seed, kind=kind)
        md = table_markdown(scores)
        parts.append(f"## {titles[kind]}\n\n{md}")
        print(f"{titles[kind]}:")
        print("  " + md.strip().splitlines()[-1].replace("**", ""))
    if a.out:
        head = (f"# onboard benchmark\n\n20 made-up exports per set, {a.rows} rows each, seed {a.seed}. "
                "Reproduce with `onboard bench --set all`.\n\n")
        Path(a.out).write_text(head + "\n".join(parts), encoding="utf-8")
        print(f"wrote {a.out}")
    return 0


def cmd_samples(a: argparse.Namespace) -> int:
    from .bench import write_samples
    Path(a.out).mkdir(parents=True, exist_ok=True)
    names = write_samples(a.out)
    print(f"wrote {', '.join(names)} and crm-contacts.json to {a.out}")
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="onboard", description=(
        "Get a customer's messy export into your format: matched with evidence, converted, uncertain parts "
        "flagged, and saved as a mapping that runs again with no AI."))
    ap.add_argument("--version", action="version", version=f"onboard {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("propose", help="match the export to the schema and write a mapping and a review sheet")
    p.add_argument("export", help="CSV, TSV, Excel .xlsx or JSON Lines")
    p.add_argument("--schema", required=True, help="the target format, as JSON")
    p.add_argument("--sheet", help="for Excel: the sheet to read (default: the first)")
    p.add_argument("--out", default="mapping.json")
    p.add_argument("--review", default="review.md")
    g = p.add_argument_group("optional: ask a model about fields still in doubt")
    g.add_argument("--model", help="model name on an OpenAI-compatible server")
    g.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    g.add_argument("--samples", type=int, default=5, help="example values per column sent to the model (0: headers only)")
    p.set_defaults(run=cmd_propose)

    q = sub.add_parser("apply", help="run a mapping on an export, with no AI")
    q.add_argument("mapping")
    q.add_argument("export")
    q.add_argument("--schema", required=True)
    q.add_argument("--sheet")
    q.add_argument("--out", default="clean.csv")
    q.add_argument("--rejects", default="rejects.csv", help="where values that couldn't be converted are listed")
    q.add_argument("--allow-review", action="store_true", help="run even if fields are still marked for review")
    q.add_argument("--strict", action="store_true", help="exit with code 3 if any value couldn't be converted")
    q.set_defaults(run=cmd_apply)

    b = sub.add_parser("bench", help="score onboard on made-up messy exports with known answers")
    b.add_argument("--set", choices=("single", "mixed", "held-out", "all"), default="all")
    b.add_argument("--rows", type=int, default=250)
    b.add_argument("--seed", type=int, default=11)
    b.add_argument("--out", help="write the tables as Markdown here")
    b.set_defaults(run=cmd_bench)

    s = sub.add_parser("samples", help="write small made-up exports and the sample schema")
    s.add_argument("--out", default="samples")
    s.set_defaults(run=cmd_samples)
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    a = parser().parse_args(argv)
    try:
        return a.run(a)
    except (ReadError, SchemaError, MappingError, ModelError, OSError) as e:
        print(f"onboard: {e}", file=sys.stderr)
        return 1
