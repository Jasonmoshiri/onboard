import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from onboard.ai import ModelError, merge, suggest
from onboard.bench import SCHEMA, run, xlsx_bytes
from onboard.cli import main
from onboard.files import ReadError, read_csv_text, read_table
from onboard.mapping import Mapping, MappingError, apply
from onboard.match import propose, words
from onboard.schema import SchemaError, parse_schema

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
schema = parse_schema(SCHEMA)


def table(text):
    return read_csv_text(text, "t.csv")


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class Headers(unittest.TestCase):
    def test_words(self):
        self.assertEqual(words("CITY_NAME"), ["city", "name"])
        self.assertEqual(words("customerEmail"), ["customer", "email"])
        self.assertEqual(words("DOB"), ["date", "of", "birth"])
        self.assertEqual(words("Cust #"), ["customer", "number"])


class Matching(unittest.TestCase):
    def mapping_for(self, text):
        t = table(text)
        matches, ignored = propose(t, schema)
        return t, {m.field: m for m in matches}, ignored

    def test_whole_names_are_split(self):
        rows = "\n".join(f"C-{i},{n},a{i}@example.com" for i, n in
                         enumerate(["Ava Carter", "Liam Nguyen", "Mia de la Cruz", "Noah Patel"] * 5))
        t, m, _ = self.mapping_for("Client No,Customer Name,Mail\n" + rows)
        self.assertEqual(m["first_name"].kind, "split_name")
        self.assertEqual(t.header[m["first_name"].columns[0]], "Customer Name")
        self.assertEqual(t.header[m["customer_id"].columns[0]], "Client No")

    def test_city_state_zip_in_one_column(self):
        rows = "\n".join(f"C-{i},Salem, MA 0197{i % 10}" for i in range(20))
        t, m, _ = self.mapping_for('ID,Location\n' + "\n".join(f'C-{i},"Salem, MA 0197{i % 10}"' for i in range(20)))
        self.assertEqual(m["state"].kind, "split_place")
        self.assertEqual(m["postal_code"].params["part"], "postal")

    def test_unknown_codes_match_by_header_and_wait_for_a_person(self):
        rows = "\n".join(f"C-{i},{(i % 3) + 1}" for i in range(30))
        t, m, _ = self.mapping_for("Customer ID,Status\n" + rows)
        self.assertEqual(t.header[m["status"].columns[0]], "Status")
        self.assertIn("not recognised", m["status"].review)

    def test_two_date_columns_are_told_apart_by_their_ranges(self):
        rows = "\n".join(f"C-{i},1970-01-{i + 1:02d},2021-02-{i + 1:02d}" for i in range(20))
        t, m, _ = self.mapping_for("ID,Dt A,Dt B\n" + rows)
        self.assertEqual(t.header[m["birth_date"].columns[0]], "Dt A")
        self.assertEqual(t.header[m["signup_date"].columns[0]], "Dt B")

    def test_merge_first_and_last_into_one_field(self):
        s = parse_schema({"fields": [{"name": "name", "type": "full_name"}, {"name": "email", "type": "email"}]})
        t = table("First,Last,Email\n" + "\n".join(f"ana,SILVA,a{i}@example.com" for i in range(10)))
        matches, _ = propose(t, s)
        m = {x.field: x for x in matches}
        self.assertEqual(m["name"].kind, "merge_name")
        result = apply(Mapping.from_matches(t, s, matches, []), t, s, allow_review=True)
        self.assertEqual(result.rows[0][0], "Ana Silva")


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.p = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def test_semicolons_cp1252_and_bom(self):
        (self.p / "a.csv").write_bytes("Name;Amount\r\nJosé;1.234,50\r\n".encode("cp1252"))
        t = read_table(self.p / "a.csv")
        self.assertEqual((t.delimiter, t.encoding, t.rows[0][0]), (";", "cp1252", "José"))
        (self.p / "b.csv").write_bytes("﻿a,b\n1,2\n".encode("utf-8"))
        self.assertEqual(read_table(self.p / "b.csv").header, ["a", "b"])

    def test_xlsx_and_json_lines(self):
        (self.p / "a.xlsx").write_bytes(xlsx_bytes(["Customer ID", "Email"], [["C-1", "a@example.com"], ["C-2", ""]]))
        t = read_table(self.p / "a.xlsx")
        self.assertEqual(t.header, ["Customer ID", "Email"])
        self.assertEqual(t.rows, [["C-1", "a@example.com"], ["C-2", ""]])
        (self.p / "b.jsonl").write_text('{"id": "C-1", "n": 2}\n{"id": "C-2"}\n', encoding="utf-8")
        self.assertEqual(read_table(self.p / "b.jsonl").rows, [["C-1", "2"], ["C-2", ""]])
        (self.p / "c.xlsx").write_text("not a zip", encoding="utf-8")
        with self.assertRaises(ReadError):
            read_table(self.p / "c.xlsx")

    def test_schema_errors(self):
        for bad in ({}, {"fields": [{"name": "x"}]}, {"fields": [{"name": "x", "type": "colour"}]},
                    {"fields": [{"name": "s", "type": "enum"}]}):
            with self.subTest(bad=bad), self.assertRaises(SchemaError):
                parse_schema(bad)


class MappingFile(unittest.TestCase):
    def test_runs_again_on_reordered_columns_and_refuses_pending_reviews(self):
        t = read_table(SAMPLES / "export-crm.csv")
        matches, ignored = propose(t, schema)
        mapping = Mapping.from_matches(t, schema, matches, ignored)
        with self.assertRaises(MappingError):
            apply(mapping, t, schema)
        status = next(r for r in mapping.rules if r.field == "status")
        status.params["map"].update({"1": "active", "2": "paused", "3": "closed"})
        status.review = None
        first = apply(mapping, t, schema)
        self.assertEqual(first.issues, [])
        order = list(reversed(range(len(t.header))))
        shuffled = type(t)(t.name, [t.header[i] for i in order], [[r[i] for i in order] for r in t.rows])
        self.assertEqual(apply(mapping, shuffled, schema).rows, first.rows)
        broken = type(t)(t.name, t.header[1:], [r[1:] for r in t.rows])
        with self.assertRaises(MappingError):
            apply(mapping, broken, schema)

    def test_duplicate_ids_are_caught(self):
        t = table("Customer ID,Email\nC-1,a@example.com\nC-1,b@example.com\nC-2,c@example.com\n")
        matches, ignored = propose(t, schema)
        result = apply(Mapping.from_matches(t, schema, matches, ignored), t, schema, allow_review=True)
        self.assertTrue(any("repeats row 1" in i["problem"] for i in result.issues))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.dir.name)

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def test_propose_review_apply(self):
        code, out, _ = cli("samples", "--out", "s")
        self.assertEqual(code, 0)
        code, out, _ = cli("propose", "s/export-crm.csv", "--schema", "s/crm-contacts.json")
        self.assertEqual(code, 0)
        self.assertIn("? status", out)
        self.assertIn("status", Path("review.md").read_text(encoding="utf-8"))
        code, _, err = cli("apply", "mapping.json", "s/export-crm.csv", "--schema", "s/crm-contacts.json")
        self.assertEqual(code, 1)
        self.assertIn("still need a person", err)
        data = json.loads(Path("mapping.json").read_text(encoding="utf-8"))
        for r in data["rules"]:
            if r["field"] == "status":
                r["params"]["map"].update({"1": "active", "2": "paused", "3": "closed"})
                r["review"] = None
        Path("mapping.json").write_text(json.dumps(data), encoding="utf-8")
        code, out, _ = cli("apply", "mapping.json", "s/export-crm.csv", "--schema", "s/crm-contacts.json", "--strict")
        self.assertEqual(code, 0, out)
        lines = Path("clean.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0].split(",")[0], "customer_id")
        self.assertEqual(len(lines), 41)

    def test_excel_goes_straight_through(self):
        cli("samples", "--out", "s")
        code, out, _ = cli("propose", "s/export-excel.xlsx", "--schema", "s/crm-contacts.json")
        self.assertIn("14 of 14 fields", out)
        code, out, _ = cli("apply", "mapping.json", "s/export-excel.xlsx", "--schema", "s/crm-contacts.json")
        self.assertEqual(code, 0)

    def test_friendly_errors(self):
        code, _, err = cli("propose", "nope.csv", "--schema", "nope.json")
        self.assertEqual(code, 1)
        self.assertIn("nope.json", err)


class Benchmark(unittest.TestCase):
    def test_small_run_is_mostly_right_and_rarely_silent(self):
        scores = run(rows=40, kind="single")
        self.assertEqual(len(scores), 20)
        cells = sum(s.cells for s in scores)
        self.assertGreater(sum(s.fields_right for s in scores) / sum(s.fields for s in scores), 0.95)
        self.assertGreater(sum(s.right for s in scores) / cells, 0.95)
        self.assertLess(sum(s.silent for s in scores) / cells, 0.005)
        status = next(s for s in scores if s.name == "status-numbers")
        self.assertIn("status", status.review)


class FakeModel(BaseHTTPRequestHandler):
    answer = {"fields": []}
    status = 200

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeModel.seen = body
        payload = json.dumps({"choices": [{"message": {"content": json.dumps(FakeModel.answer)}}]}).encode()
        self.send_response(FakeModel.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_a_suggestion_fills_a_field_but_still_needs_a_person(self):
        s = parse_schema({"fields": [{"name": "customer_id", "type": "id"}, {"name": "segment", "type": "string"}]})
        t = table("Customer ID,Tier Bucket\n" + "\n".join(f"C-{i},gold" for i in range(10)))
        matches, _ = propose(t, s)
        seg = next(m for m in matches if m.field == "segment")
        self.assertEqual(seg.columns, [])
        FakeModel.status = 200
        FakeModel.answer = {"fields": [{"field": "segment", "column": "Tier Bucket", "reason": "tiers are segments"},
                                       {"field": "segment", "column": "Not There", "reason": "made up"}]}
        tips = suggest(t, s, matches, base_url=self.url, model="tiny")
        self.assertEqual([x.column for x in tips], ["Tier Bucket"])
        self.assertLessEqual(len(FakeModel.seen["messages"][1]["content"]), 4000)
        self.assertEqual(merge(t, s, matches, tips, "tiny"), 1)
        self.assertEqual(t.header[seg.columns[0]], "Tier Bucket")
        self.assertIn("suggested by tiny", seg.review)

    def test_server_errors_are_reported(self):
        s = parse_schema({"fields": [{"name": "segment", "type": "string"}]})
        t = table("Something\nx\n")
        matches, _ = propose(t, s)
        FakeModel.status = 500
        with self.assertRaises(ModelError):
            suggest(t, s, matches, base_url=self.url, model="tiny")
        FakeModel.status = 200
        with self.assertRaises(ModelError):
            suggest(t, s, matches, base_url="http://127.0.0.1:9/v1", model="tiny")


if __name__ == "__main__":
    unittest.main()
