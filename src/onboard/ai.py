"""Ask a language model about the fields still in doubt. Optional; onboard works without it.

The model sees the target fields in doubt, the export's headers and a few example
values per column (or headers only, with samples=0). It never sees the whole file.
Its answer is a suggestion: it can fill a field that nothing matched or settle a
weak match, but the field keeps a review note naming the model, so a person still
approves it, and the saved mapping runs with no model at all.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .convert import KINDS, present
from .files import Table
from .match import Match
from .schema import Schema


class ModelError(RuntimeError):
    pass


@dataclass
class Suggestion:
    field: str
    column: str | None
    reason: str


SYSTEM = ("You map columns of a customer's data export to the fields of a target system. Answer only from the "
          "headers and example values given. If no column fits a field, say null. Never invent a column.")


def _ask(base_url: str, model: str, messages: list[dict], timeout: float = 120) -> str:
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_schema", "json_schema": {"name": "mapping", "strict": True, "schema": {
            "type": "object", "additionalProperties": False, "required": ["fields"],
            "properties": {"fields": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["field", "column", "reason"],
                "properties": {"field": {"type": "string"}, "column": {"type": ["string", "null"]},
                               "reason": {"type": "string"}}}}}}}},
    }
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("ONBOARD_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            detail = e.read(300).decode("utf-8", "replace")
        finally:
            e.close()
        raise ModelError(f"the model server said {e.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ModelError(f"can't reach the model server at {base_url}: {e}") from None
    except json.JSONDecodeError:
        raise ModelError("the model server didn't answer with JSON") from None
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ModelError("the model's answer has no message in it") from None


def suggest(table: Table, schema: Schema, matches: list[Match], *, base_url: str, model: str,
            samples: int = 5) -> list[Suggestion]:
    doubt = [m for m in matches if m.review and m.kind not in ("split_name", "merge_name", "split_place")]
    if not doubt:
        return []
    columns = []
    for i, h in enumerate(table.header):
        vals = present(table.column(i))
        columns.append({"header": h, "examples": list(dict.fromkeys(vals))[:samples]} if samples else {"header": h})
    fields = []
    for m in doubt:
        f = schema.get(m.field)
        item = {"field": f.name, "type": f.type}
        if f.values:
            item["allowed values"] = list(f.values)
        fields.append(item)
    prompt = json.dumps({"fields in doubt": fields, "export columns": columns}, ensure_ascii=False, indent=1)
    text = _ask(base_url, model, [{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": "Which column fills each field?\n" + prompt}])
    try:
        data = json.loads(text[text.index("{"):text.rindex("}") + 1])
        items = data["fields"]
    except (ValueError, KeyError, TypeError):
        raise ModelError("the model's answer isn't the JSON asked for") from None
    wanted = {m.field for m in doubt}
    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or it.get("field") not in wanted:
            continue
        col = it.get("column")
        if col is not None and col not in table.header:
            continue  # a column that isn't there: ignore rather than guess
        out.append(Suggestion(it["field"], col, str(it.get("reason", ""))[:300]))
    return out


def merge(table: Table, schema: Schema, matches: list[Match], suggestions: list[Suggestion], model: str) -> int:
    """Fold the model's suggestions into the matches. Returns how many fields changed."""
    by_field = {m.field: m for m in matches}
    taken = {c for m in matches if not m.review for c in m.columns}
    changed = 0
    for s in suggestions:
        m = by_field[s.field]
        if s.column is None:
            m.review = f"{m.review}; {model} also found no column for it"
            continue
        i = table.header.index(s.column)
        if i in taken:
            m.review = f"{m.review}; {model} suggests {s.column!r}, which already fills another field"
            continue
        f = schema.get(s.field)
        detected = KINDS[f.type][0](table.column(i)[:400], f, schema)
        if [i] != m.columns:
            m.columns = [i]
            m.params = dict(detected.params)
            changed += 1
        m.evidence = [*m.evidence, f"{model}: {s.reason}"]
        note = f"suggested by {model}: {s.column!r} ({detected.score:.0%} of values read as {f.type.replace('_', ' ')})"
        m.review = note if not detected.doubt else f"{note}; {detected.doubt}"
    return changed
