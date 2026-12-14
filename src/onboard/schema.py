"""The target format: the fields your system expects, their types, and what's allowed."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

TYPES = ("id", "string", "email", "phone", "date", "money", "decimal", "integer", "boolean", "enum",
         "country", "us_state", "postal_code", "first_name", "last_name", "full_name", "city")


class SchemaError(ValueError):
    pass


@dataclass
class Field:
    name: str
    type: str
    required: bool = False
    aliases: tuple[str, ...] = ()
    values: dict[str, tuple[str, ...]] = field(default_factory=dict)   # enum: canonical -> synonyms
    min: str | None = None                                             # dates: ISO bounds
    max: str | None = None
    unique: bool = False


@dataclass
class Schema:
    name: str
    fields: list[Field]
    country: str = "US"          # for phone numbers and postal codes written without a country
    currency: str = "USD"
    date_order: str | None = None  # "MDY" or "DMY" when the source's dates can't tell

    def get(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)

    def has(self, type_: str) -> list[Field]:
        return [f for f in self.fields if f.type == type_]


def load_schema(path: str | Path) -> Schema:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except OSError as e:
        raise SchemaError(f"{p}: {e.strerror or e}") from None
    except json.JSONDecodeError as e:
        raise SchemaError(f"{p.name}: not valid JSON ({e.msg}, line {e.lineno})") from None
    return parse_schema(data, p.name)


def parse_schema(data: dict, where: str = "schema") -> Schema:
    if not isinstance(data, dict) or not isinstance(data.get("fields"), list) or not data["fields"]:
        raise SchemaError(f"{where}: needs a list of fields")
    fields = []
    seen = set()
    for i, raw in enumerate(data["fields"], 1):
        if not isinstance(raw, dict) or "name" not in raw or "type" not in raw:
            raise SchemaError(f"{where} field {i}: needs a name and a type")
        name, type_ = str(raw["name"]), str(raw["type"])
        if type_ not in TYPES:
            raise SchemaError(f"{where} field {name!r}: unknown type {type_!r} (use one of: {', '.join(TYPES)})")
        if name in seen:
            raise SchemaError(f"{where}: field {name!r} appears twice")
        seen.add(name)
        values: dict[str, tuple[str, ...]] = {}
        if type_ == "enum":
            v = raw.get("values")
            if isinstance(v, list):
                values = {str(x): () for x in v}
            elif isinstance(v, dict):
                values = {str(k): tuple(str(s) for s in (syn or ())) for k, syn in v.items()}
            if not values:
                raise SchemaError(f"{where} field {name!r}: an enum needs its values")
        fields.append(Field(name, type_, bool(raw.get("required", False)),
                            tuple(str(a) for a in raw.get("aliases", ())), values,
                            raw.get("min"), raw.get("max"), bool(raw.get("unique", False))))
    order = data.get("date_order")
    if order not in (None, "MDY", "DMY"):
        raise SchemaError(f"{where}: date_order must be MDY or DMY")
    return Schema(str(data.get("name", "target")), fields, str(data.get("country", "US")).upper(),
                  str(data.get("currency", "USD")).upper(), order)
