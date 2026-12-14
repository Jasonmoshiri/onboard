---
name: customer-import
description: Bring a customer's data export (CSV, Excel, JSON Lines) into a target format with onboard. Use when someone has a messy export to load into a CRM, database or app, wants column matching explained, or needs a repeatable import mapping.
---

# Customer import with onboard

Install: `pip install "onboard @ git+https://github.com/Jasonmoshiri/onboard"`.

## 1. Describe the target

Write the target format as JSON: each field's name and type, plus `required`, `unique`, `aliases`, enum `values` with synonyms, and date `min`/`max`. Date ranges matter when the export has more than one date column. Set `country` and `currency` to the customer's defaults.

## 2. Propose

```console
onboard propose export.csv --schema target.json
```

Read `review.md`. For each field marked `?`, find out the answer rather than guess:
- unknown codes: ask the customer what each code means, then fill `params.map` in `mapping.json`;
- day/month order: ask, or set `date_order` in the schema;
- two columns that fit equally: check a few rows with the customer.

Then set that rule's `review` to null. Don't clear a review note without an answer.

An optional model can suggest columns for fields in doubt (`--model`, `--base-url`). It sees headers and five example values per column; use `--samples 0` if the data is sensitive. Its suggestions still need a person.

## 3. Apply

```console
onboard apply mapping.json export.csv --schema target.json --out clean.csv --rejects rejects.csv
```

Report the row count, how many values went to `rejects.csv` and why, and the fixes listed (restored ZIP zeros, dropped phone extensions). Keep `mapping.json` with the project: next month's export runs with the same command and no AI.
