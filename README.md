# onboard

[![tests](https://github.com/Jasonmoshiri/onboard/actions/workflows/ci.yml/badge.svg)](https://github.com/Jasonmoshiri/onboard/actions/workflows/ci.yml)

**Get a customer's messy export into your system, and keep the recipe.**

The first week of most AI rollouts goes on getting the customer's data in. Their export arrives with columns called `Cust #` and `DOB`, dates written day-first, names in one column, amounts with commas for decimals, and status codes nobody wrote down. Someone fixes it by hand in a spreadsheet, and does it all again next month.

onboard takes the export and your target format. It does five things:

1. **Matches columns with evidence:** what the header says, and whether the values fit.
2. **Converts every value:** dates, phone numbers, money, names, yes/no, countries, states, codes.
3. **Flags only what it can't settle for a person**, such as day/month order that can't be told apart, codes it doesn't know, or two columns that fit equally well.
4. **Leaves the rest alone.**
5. **Saves the approved result as a plain mapping file**, which runs on next month's export with no AI at all.

Plain Python 3.11 or newer, no dependencies. It reads CSV in any common shape, Excel `.xlsx`, and JSON Lines.

## Try it

```console
pip install "onboard @ git+https://github.com/Jasonmoshiri/onboard"
onboard samples --out samples        # three made-up exports and a sample CRM schema
onboard propose samples/export-crm.csv --schema samples/crm-contacts.json
```

```text
export-crm.csv: 40 rows, 13 columns -> crm-contacts: 13 of 14 fields matched with clear evidence
    customer_id            <- Member ID
    first_name             <- Name
    last_name              <- Name
    email                  <- EMAIL_ADDR
    phone                  <- PHONE_1
    birth_date             <- Birthday
    signup_date            <- Start Dt
    city                   <- CITY_NAME
    state                  <- STATE_CODE
    postal_code            <- Zip
    country                <- COUNTRY_NAME
    lifetime_value         <- LTV
  ? status                 <- Status   (weak match (score 0.60); 3 value(s) not recognised ('1', '3', '2'); add them to the map)
    marketing_opt_in       <- Newsletter
40 value(s) couldn't be converted safely
wrote mapping.json and review.md
next: fix or accept the 1 field(s) marked ? in mapping.json (set "review" to null), then run: onboard apply mapping.json samples/export-crm.csv --schema samples/crm-contacts.json
```

Look at what it settled without being asked:
- **Names:** `Name` holds whole names, so it split them into first and last.
- **Phone numbers:** `562.555.0135` and `6045550137` both became `+1` numbers.
- **Amounts:** `$19,928.67` and `USD 16945.76` both became plain amounts.

The one thing it couldn't know is what status `1`, `2` and `3` mean, so it asks (those are the 40 values it couldn't convert: one per row). `review.md` lists every match with its evidence, such as `header 'PHONE_1' vs 'phone': 0.85; 100% of values read as phone numbers`. `mapping.json` holds the rule a person finishes by filling in the map and clearing the review note:

```json
{
  "field": "status",
  "columns": ["Status"],
  "how": "enum",
  "params": {"map": {"1": "active", "2": "paused", "3": "closed"}, "unknown": ["1", "2", "3"]},
  "score": 0.6,
  "evidence": ["header 'Status' vs 'status': 1.00", "0% of values are one of the allowed values"],
  "review": null
}
```

Then run it, with no AI involved:

```console
$ onboard apply mapping.json samples/export-crm.csv --schema samples/crm-contacts.json --out clean.csv
wrote 40 rows to clean.csv; 0 value(s) left empty for a person in 0 row(s)
$ head -2 clean.csv
customer_id,first_name,last_name,email,phone,birth_date,signup_date,city,state,postal_code,country,lifetime_value,status,marketing_opt_in
C-10000,Arjun,Novak,arjun.novak0@example.com,+15625550135,1956-05-02,2016-09-25,Georgetown,TX,02718,US,19928.67,active,true
```

`apply` refuses to run while any field still carries a review note. Values it can't convert safely are left empty and listed in `rejects.csv` with the reason, rather than guessed. The mapping names columns by header, so next month's export can arrive with its columns in a different order.

## The target format

A JSON file listing your fields and their types:

```json
{
  "name": "crm-contacts",
  "country": "US",
  "currency": "USD",
  "fields": [
    {"name": "customer_id", "type": "id", "required": true, "unique": true},
    {"name": "birth_date", "type": "date", "min": "1900-01-01", "max": "2010-12-31"},
    {"name": "status", "type": "enum", "values": {"active": ["live"], "paused": ["on hold"], "closed": ["cancelled"]}}
  ]
}
```

Types: `id`, `string`, `email`, `phone`, `date`, `money`, `decimal`, `integer`, `boolean`, `enum`, `country`, `us_state`, `postal_code`, `first_name`, `last_name`, `full_name`, `city`. Date ranges do double duty. They catch impossible values, and they tell a birth date from a signup date when both columns hold dates. `country` and `currency` are the defaults for phone numbers, postal codes and amounts written without one. The full sample is [samples/crm-contacts.json](samples/crm-contacts.json).

## What it handles

| Problem | What onboard does |
|---|---|
| Headers like `Cust #`, `DOB`, `CITY_NAME`, `customerEmail` | Expands abbreviations, splits words, and scores the header against each field and its aliases |
| One `Name` column, or `LAST, First` | Splits it into first and last, keeping particles (`de la Cruz`) and dropping titles (`Dr.`) |
| `First` and `Last` columns for one full-name field | Joins them |
| `City, ST 12345` in one column | Splits it into city, state and ZIP |
| Dates as `03/04/1990`, `04.03.1990`, `4 Mar 1990`, Excel day numbers, `05/03/45` | Settles the format per column. Day/month order comes from the values when it can, and is flagged when no value says |
| Phones in any format, with extensions | Converts to E.164, using the row's own country for national numbers. Dropped extensions are noted |
| `$1,234.50`, `1.234,50`, `(12.00)`, `USD 99` | Reads the decimal mark from the whole column; negatives in parentheses. Never converts currencies: a euro amount in a dollar field is flagged |
| `Y`/`N`, `x`/blank, `TRUE`, `Subscribed` | Yes/no, with blank meaning no in a column of ticks |
| Codes such as `A`/`P`/`C` or `Live`/`On hold` | Matched to your allowed values and their synonyms. Unknown codes go to a person |
| `United States`, `U.S.A.`, `Calif.`, ZIPs that lost a leading zero | ISO country codes, state codes, the zeros put back |
| `N/A`, `-`, `NULL`, padded cells, Windows-1252, semicolons | Read as empty, trimmed, decoded, sniffed |

### Optional: a model for the fields in doubt

```console
onboard propose export.csv --schema crm.json --model qwen3-8b --base-url http://127.0.0.1:8080/v1
```

Any OpenAI-compatible server works, local or hosted, with your own key (`ONBOARD_API_KEY`). The model sees only the fields still in doubt, the headers and five example values per column. Use `--samples 0` to send headers only; the model never sees the whole file. Its answer is a suggestion: the field keeps a review note naming the model, so a person still signs off, and the saved mapping runs without it.

## Results

onboard was measured on made-up exports with known answers. One clean table of 250 customers was rendered twenty ways, each the way real exports go wrong ([bench.py](src/onboard/bench.py)). Every value ends up in one of three places: right; flagged for a person; or wrong with no flag. The last is the one that matters, because nobody looks at it.

| 20 exports per set, 250 rows each (70,000 values) | Fields matched | Values right | Flagged for a person | Wrong, no flag |
|---|---:|---:|---:|---:|
| One problem per export | 280/280 | 99.2% | 0.8% | 6 values (0.01%) |
| Three problems at once | 280/280 | 97.9% | 2.0% | 34 values (0.05%) |
| Three problems at once, header names it was never tuned on | 280/280 | 98.3% | 1.7% | 21 values (0.03%) |

- Every unflagged error (61 across the three sets) is the same thing: a surname starting with a particle, in an export written in capitals. `DE LA CRUZ` becomes `De la Cruz` where the original was `de la Cruz`, and nothing in the export says which it was.
- What gets flagged is what should be:
  - status codes `1`/`2`/`3` that no one could map without being told;
  - day/month dates where every day is 12 or under;
  - addresses outside the US in a `City, ST 12345` column.
- The first run of the header set the matcher was tuned on found a real bug, and the fix went in before the numbers above: underscores didn't split words, so `CITY_NAME` read as one unknown word. The same run added common synonyms such as client/member/account for customer, `No` and `Ref` for an id, and town for city. The third set was written after that. Its first run scored 280/280, 98.3% right and 21 unflagged; it also showed that `N.J.` wasn't read as a state. That fix, for every state written with dots, moved 25 of its values from flagged to right and changed nothing else.

Per-export tables are in [docs/results.md](docs/results.md). Rebuild them with `onboard bench --set all` (about a minute).

## What it does not do

- It doesn't convert currencies, guess what an unknown code means, or invent a value it couldn't read. Those go to a person.
- The benchmark is made up, and the same person wrote the exports and the matcher. The held-out header set is there to limit that, not to remove it. Your exports will find cases it hasn't seen; the flags exist for that.
- Capitals lost to an export written in capitals stay lost (see above). Names in mixed case are left exactly as written.
- It maps one export file to one flat target. Joining several files, or nested targets, is out of scope.

## Development

```console
git clone https://github.com/Jasonmoshiri/onboard && cd onboard
python -m unittest discover -s tests -v       # with PYTHONPATH=src, or after pip install -e .
onboard bench --set all --out docs/results.md
```

The tests cover:
- every converter's edge cases;
- matching: split names, joined names, `City, ST ZIP`, unknown codes, and two date columns told apart by range;
- reading CSV in odd encodings, real `.xlsx` files and JSON Lines;
- a mapping running again on reordered columns;
- the command line end to end;
- the optional model step, against a fake server.

An [Agent Skill](skills/customer-import/SKILL.md) is included, so a coding agent can run an import and explain what needs a person.

## How it's built

I ship software by directing AI coding agents and owning its correctness. onboard was built with Claude Code. The matcher is deterministic and explains every match, and the results above were measured, including where the first run fell short.

## License

MIT
