# onboard benchmark

20 made-up exports per set, 250 rows each, seed 11. Reproduce with `onboard bench --set all`.

## One problem per export

| Export | What's messy | Fields matched | Values right | Flagged for a person | Wrong, no flag |
|---|---|---:|---:|---:|---:|
| renamed | headers renamed, values clean | 14/14 | 100.0% | 0.0% | 0.00% |
| full-name | first and last name in one column | 14/14 | 100.0% | 0.0% | 0.00% |
| last-comma-first | 'LAST, First' in one column | 14/14 | 99.9% | 0.0% | 0.06% |
| us-dates | month/day/year dates | 14/14 | 100.0% | 0.0% | 0.00% |
| eu-export | semicolons, day.month.year dates, comma decimals | 14/14 | 100.0% | 0.0% | 0.00% |
| excel | Excel day numbers for dates, ZIP codes that lost their leading zeros | 14/14 | 100.0% | 0.0% | 0.00% |
| text-dates | dates written out ('12 Mar 2021', 'Mar 12, 2021') | 14/14 | 100.0% | 0.0% | 0.00% |
| phones | phone numbers in every format, some with extensions | 14/14 | 100.0% | 0.0% | 0.00% |
| money | amounts with $, thousands commas, USD and (negatives) | 14/14 | 100.0% | 0.0% | 0.00% |
| status-letters | status as A / P / C | 14/14 | 100.0% | 0.0% | 0.00% |
| status-numbers | status as 1 / 2 / 3 (no way to know which is which) | 14/14 | 92.9% | 7.1% | 0.00% |
| ticks | opt-in as x or blank, status in words | 14/14 | 100.0% | 0.0% | 0.00% |
| yes-no | opt-in as Y / N, countries by name | 14/14 | 100.0% | 0.0% | 0.00% |
| state-names | states written out or abbreviated ('Calif.') | 14/14 | 100.0% | 0.0% | 0.00% |
| place | 'City, ST 12345' in one column | 14/14 | 97.3% | 2.7% | 0.00% |
| extra-columns | extra columns: notes, a modified date, a row number, a sales rep | 14/14 | 100.0% | 0.0% | 0.00% |
| caps | CAPS headers and CAPS values | 14/14 | 99.9% | 0.0% | 0.11% |
| nulls | N/A, -, NULL and blanks in optional fields | 14/14 | 100.0% | 0.0% | 0.00% |
| ambiguous-dates | day/month/year signup dates where every day is 12 or under | 14/14 | 93.5% | 6.5% | 0.00% |
| cp1252 | Windows-1252 encoding, padded cells, two-digit years | 14/14 | 100.0% | 0.0% | 0.00% |
| **all 20** | | **280/280** | **99.2%** | **0.8%** | **0.01%** |

## Three problems per export

| Export | What's messy | Fields matched | Values right | Flagged for a person | Wrong, no flag |
|---|---|---:|---:|---:|---:|
| extra-columns + ambiguous-dates + cp1252 | extra columns: notes, a modified date, a row number, a sales rep; day/month/year signup dates where every day is 12 or under; Windows-1252 encoding, padded cells, two-digit years | 14/14 | 93.5% | 6.5% | 0.00% |
| text-dates + full-name + nulls | dates written out ('12 Mar 2021', 'Mar 12, 2021'); first and last name in one column; N/A, -, NULL and blanks in optional fields | 14/14 | 100.0% | 0.0% | 0.00% |
| status-numbers + caps + full-name | status as 1 / 2 / 3 (no way to know which is which); CAPS headers and CAPS values; first and last name in one column | 14/14 | 92.8% | 7.1% | 0.03% |
| cp1252 + eu-export + state-names | Windows-1252 encoding, padded cells, two-digit years; semicolons, day.month.year dates, comma decimals; states written out or abbreviated ('Calif.') | 14/14 | 100.0% | 0.0% | 0.00% |
| cp1252 + phones + status-letters | Windows-1252 encoding, padded cells, two-digit years; phone numbers in every format, some with extensions; status as A / P / C | 14/14 | 100.0% | 0.0% | 0.00% |
| text-dates + ambiguous-dates + phones | dates written out ('12 Mar 2021', 'Mar 12, 2021'); day/month/year signup dates where every day is 12 or under; phone numbers in every format, some with extensions | 14/14 | 93.6% | 6.4% | 0.00% |
| phones + text-dates + state-names | phone numbers in every format, some with extensions; dates written out ('12 Mar 2021', 'Mar 12, 2021'); states written out or abbreviated ('Calif.') | 14/14 | 100.0% | 0.0% | 0.00% |
| us-dates + cp1252 + phones | month/day/year dates; Windows-1252 encoding, padded cells, two-digit years; phone numbers in every format, some with extensions | 14/14 | 100.0% | 0.0% | 0.00% |
| excel + status-numbers | Excel day numbers for dates, ZIP codes that lost their leading zeros; status as 1 / 2 / 3 (no way to know which is which) | 14/14 | 92.9% | 7.1% | 0.00% |
| eu-export + last-comma-first + nulls | semicolons, day.month.year dates, comma decimals; 'LAST, First' in one column; N/A, -, NULL and blanks in optional fields | 14/14 | 99.7% | 0.0% | 0.34% |
| money + caps + us-dates | amounts with $, thousands commas, USD and (negatives); CAPS headers and CAPS values; month/day/year dates | 14/14 | 99.9% | 0.0% | 0.09% |
| nulls + excel + us-dates | N/A, -, NULL and blanks in optional fields; Excel day numbers for dates, ZIP codes that lost their leading zeros; month/day/year dates | 14/14 | 100.0% | 0.0% | 0.00% |
| last-comma-first + us-dates | 'LAST, First' in one column; month/day/year dates | 14/14 | 99.7% | 0.0% | 0.29% |
| ticks + yes-no + us-dates | opt-in as x or blank, status in words; opt-in as Y / N, countries by name; month/day/year dates | 14/14 | 100.0% | 0.0% | 0.00% |
| cp1252 + ambiguous-dates | Windows-1252 encoding, padded cells, two-digit years; day/month/year signup dates where every day is 12 or under | 14/14 | 93.6% | 6.4% | 0.00% |
| nulls + full-name + status-numbers | N/A, -, NULL and blanks in optional fields; first and last name in one column; status as 1 / 2 / 3 (no way to know which is which) | 14/14 | 92.9% | 7.1% | 0.00% |
| excel + nulls | Excel day numbers for dates, ZIP codes that lost their leading zeros; N/A, -, NULL and blanks in optional fields | 14/14 | 100.0% | 0.0% | 0.00% |
| money + ticks + phones | amounts with $, thousands commas, USD and (negatives); opt-in as x or blank, status in words; phone numbers in every format, some with extensions | 14/14 | 100.0% | 0.0% | 0.00% |
| state-names + nulls + caps | states written out or abbreviated ('Calif.'); N/A, -, NULL and blanks in optional fields; CAPS headers and CAPS values | 14/14 | 99.8% | 0.0% | 0.23% |
| state-names + extra-columns + phones | states written out or abbreviated ('Calif.'); extra columns: notes, a modified date, a row number, a sales rep; phone numbers in every format, some with extensions | 14/14 | 100.0% | 0.0% | 0.00% |
| **all 20** | | **280/280** | **97.9%** | **2.0%** | **0.05%** |

## Three problems per export, header names never used to tune the matcher

| Export | What's messy | Fields matched | Values right | Flagged for a person | Wrong, no flag |
|---|---|---:|---:|---:|---:|
| extra-columns + ambiguous-dates + cp1252 | extra columns: notes, a modified date, a row number, a sales rep; day/month/year signup dates where every day is 12 or under; Windows-1252 encoding, padded cells, two-digit years | 14/14 | 93.5% | 6.5% | 0.00% |
| nulls + us-dates + last-comma-first | N/A, -, NULL and blanks in optional fields; month/day/year dates; 'LAST, First' in one column | 14/14 | 99.9% | 0.0% | 0.11% |
| us-dates + extra-columns + status-letters | month/day/year dates; extra columns: notes, a modified date, a row number, a sales rep; status as A / P / C | 14/14 | 100.0% | 0.0% | 0.00% |
| last-comma-first + caps + state-names | 'LAST, First' in one column; CAPS headers and CAPS values; states written out or abbreviated ('Calif.') | 14/14 | 99.8% | 0.0% | 0.23% |
| eu-export + full-name | semicolons, day.month.year dates, comma decimals; first and last name in one column | 14/14 | 100.0% | 0.0% | 0.00% |
| state-names + place + phones | states written out or abbreviated ('Calif.'); 'City, ST 12345' in one column; phone numbers in every format, some with extensions | 14/14 | 97.4% | 2.6% | 0.00% |
| phones + extra-columns + status-letters | phone numbers in every format, some with extensions; extra columns: notes, a modified date, a row number, a sales rep; status as A / P / C | 14/14 | 100.0% | 0.0% | 0.00% |
| state-names + excel | states written out or abbreviated ('Calif.'); Excel day numbers for dates, ZIP codes that lost their leading zeros | 14/14 | 100.0% | 0.0% | 0.00% |
| nulls + status-letters + money | N/A, -, NULL and blanks in optional fields; status as A / P / C; amounts with $, thousands commas, USD and (negatives) | 14/14 | 100.0% | 0.0% | 0.00% |
| phones + cp1252 + full-name | phone numbers in every format, some with extensions; Windows-1252 encoding, padded cells, two-digit years; first and last name in one column | 14/14 | 100.0% | 0.0% | 0.00% |
| excel + extra-columns + ticks | Excel day numbers for dates, ZIP codes that lost their leading zeros; extra columns: notes, a modified date, a row number, a sales rep; opt-in as x or blank, status in words | 14/14 | 100.0% | 0.0% | 0.00% |
| ambiguous-dates + yes-no + last-comma-first | day/month/year signup dates where every day is 12 or under; opt-in as Y / N, countries by name; 'LAST, First' in one column | 14/14 | 93.2% | 6.5% | 0.26% |
| state-names + cp1252 + full-name | states written out or abbreviated ('Calif.'); Windows-1252 encoding, padded cells, two-digit years; first and last name in one column | 14/14 | 100.0% | 0.0% | 0.00% |
| us-dates + nulls | month/day/year dates; N/A, -, NULL and blanks in optional fields | 14/14 | 100.0% | 0.0% | 0.00% |
| yes-no + status-numbers + excel | opt-in as Y / N, countries by name; status as 1 / 2 / 3 (no way to know which is which); Excel day numbers for dates, ZIP codes that lost their leading zeros | 14/14 | 92.9% | 7.1% | 0.00% |
| state-names + money + ticks | states written out or abbreviated ('Calif.'); amounts with $, thousands commas, USD and (negatives); opt-in as x or blank, status in words | 14/14 | 100.0% | 0.0% | 0.00% |
| place + state-names + nulls | 'City, ST 12345' in one column; states written out or abbreviated ('Calif.'); N/A, -, NULL and blanks in optional fields | 14/14 | 96.7% | 3.3% | 0.00% |
| status-numbers + full-name + excel | status as 1 / 2 / 3 (no way to know which is which); first and last name in one column; Excel day numbers for dates, ZIP codes that lost their leading zeros | 14/14 | 92.9% | 7.1% | 0.00% |
| yes-no + us-dates | opt-in as Y / N, countries by name; month/day/year dates | 14/14 | 100.0% | 0.0% | 0.00% |
| nulls + cp1252 + text-dates | N/A, -, NULL and blanks in optional fields; Windows-1252 encoding, padded cells, two-digit years; dates written out ('12 Mar 2021', 'Mar 12, 2021') | 14/14 | 100.0% | 0.0% | 0.00% |
| **all 20** | | **280/280** | **98.3%** | **1.7%** | **0.03%** |
