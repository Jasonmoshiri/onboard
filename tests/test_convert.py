import unittest

from onboard.convert import (convert, detect_boolean, detect_date, detect_enum, detect_money, split_name,
                             smart_case)
from onboard.schema import Field, Schema

US = Schema("t", [], "US", "USD")
UK = Schema("t", [], "GB", "GBP")


def conv(value, f, params=None, schema=US, row=None):
    return convert(value, f, params or {}, schema, row or {})


class Dates(unittest.TestCase):
    birth = Field("birth_date", "date", min="1900-01-01", max="today")

    def test_formats(self):
        cases = [
            (["1990-03-04", "1985-12-25"], "%Y-%m-%d"),
            (["03/04/1990", "12/25/1985"], "%m/%d/%Y"),
            (["04.03.1990", "25.12.1985"], "%d.%m.%Y"),
            (["4 Mar 1990", "25 Dec 1985"], "%d %b %Y"),
            (["Mar 4, 1990", "Dec 25, 1985"], "%b %d, %Y"),
            (["32936", "31406"], "excel"),
        ]
        for values, fmt in cases:
            with self.subTest(fmt=fmt):
                d = detect_date(values, self.birth, US)
                self.assertEqual(d.params["format"], fmt)
                self.assertIsNone(d.doubt)

    def test_ambiguous_order_is_flagged_and_follows_the_country(self):
        values = ["03/04/1990", "05/06/1985", "11/12/2000"]
        us = detect_date(values, self.birth, US)
        uk = detect_date(values, self.birth, UK)
        self.assertEqual(us.params["format"], "%m/%d/%Y")
        self.assertEqual(uk.params["format"], "%d/%m/%Y")
        self.assertIn("can't be told apart", us.doubt)
        hinted = detect_date(values, self.birth, Schema("t", [], "US", "USD", "DMY"))
        self.assertEqual(hinted.params["format"], "%d/%m/%Y")

    def test_ranges_pick_between_readings(self):
        signup = Field("signup", "date", min="2005-01-01", max="today")
        self.assertEqual(conv("2021-03-04", signup, {"format": "%Y-%m-%d"}).value, "2021-03-04")
        self.assertIsNotNone(conv("1999-03-04", signup, {"format": "%Y-%m-%d"}).issue)

    def test_two_digit_years_land_in_the_past(self):
        self.assertEqual(conv("05/03/45", self.birth, {"format": "%m/%d/%y"}).value, "1945-05-03")

    def test_stray_formats_are_converted_but_flagged(self):
        c = conv("1990-03-04", self.birth, {"format": "%m/%d/%Y"})
        self.assertEqual(c.value, "1990-03-04")
        self.assertIsNotNone(c.issue)
        self.assertIsNotNone(conv("someday", self.birth, {"format": "%m/%d/%Y"}).issue)


class Phones(unittest.TestCase):
    f = Field("phone", "phone")

    def test_north_american_formats(self):
        for raw in ["(212) 555-0134", "212-555-0134", "212.555.0134", "+1 212 555 0134", "2125550134",
                    "1-212-555-0134"]:
            with self.subTest(raw=raw):
                self.assertEqual(conv(raw, self.f).value, "+12125550134")

    def test_extensions_and_bad_numbers(self):
        c = conv("212-555-0134 x12", self.f)
        self.assertEqual(c.value, "+12125550134")
        self.assertIn("extension", c.note)
        self.assertIsNotNone(conv("555-0134", self.f).issue)
        self.assertIsNotNone(conv("call me", self.f).issue)

    def test_the_row_country_sets_the_calling_code(self):
        self.assertEqual(conv("020 7946 0123", self.f, row={"country": "GB"}).value, "+442079460123")
        self.assertEqual(conv("+49 30 1234567", self.f).value, "+49301234567")


class Money(unittest.TestCase):
    f = Field("ltv", "money")

    def test_decimal_marks_are_read_from_the_column(self):
        self.assertEqual(detect_money(["1,234.50", "99.00", "12.5"], self.f, US).params["mark"], ".")
        self.assertEqual(detect_money(["1.234,50", "99,00", "12,5"], self.f, US).params["mark"], ",")

    def test_values(self):
        cases = [("$1,234.50", ".", "1234.50"), ("(12.00)", ".", "-12.00"), ("-$5.10", ".", "-5.10"),
                 ("USD 1234.5", ".", "1234.50"), ("1.234,50", ",", "1234.50"), ("12-", ".", "-12.00")]
        for raw, mark, want in cases:
            with self.subTest(raw=raw):
                self.assertEqual(conv(raw, self.f, {"mark": mark}).value, want)

    def test_currency_mismatch_is_not_converted(self):
        self.assertIsNotNone(conv("€12.00", self.f, {"mark": "."}).issue)
        d = detect_money(["€12,00", "€3,50"], self.f, US)
        self.assertIn("doesn't convert currencies", d.doubt)


class Codes(unittest.TestCase):
    def test_booleans_with_ticks(self):
        f = Field("opt", "boolean")
        d = detect_boolean(["x", "", "x", ""], f, US)
        self.assertEqual(d.params["blank"], "false")
        self.assertEqual(conv("", f, d.params).value, "false")
        self.assertEqual(conv("Yes", f).value, "true")
        self.assertIsNotNone(conv("maybe", f).issue)

    def test_enum_codes_prefixes_and_unknowns(self):
        f = Field("status", "enum", values={"active": ("live",), "paused": (), "closed": ("cancelled",)})
        d = detect_enum(["A", "P", "C", "Live", "cancelled", "Z"], f, US)
        self.assertEqual(d.params["map"]["a"], "active")
        self.assertEqual(d.params["unknown"], ["z"])
        self.assertIn("not recognised", d.doubt)
        self.assertEqual(conv("LIVE", f, d.params).value, "active")
        self.assertIsNotNone(conv("Z", f, d.params).issue)

    def test_countries_states_postal_email(self):
        self.assertEqual(conv("United States of America", Field("c", "country")).value, "US")
        self.assertEqual(conv("Deutschland", Field("c", "country")).value, "DE")
        for written, code in (("Calif.", "CA"), ("N.J.", "NJ"), ("D.C.", "DC"), ("W. Va.", "WV"), ("N. Dak.", "ND")):
            self.assertEqual(conv(written, Field("s", "us_state")).value, code)
        self.assertEqual(conv("Ontario", Field("s", "us_state"), row={"country": "CA"}).value, "Ontario")
        z = conv("2134", Field("z", "postal_code"))
        self.assertEqual((z.value, z.note), ("02134", "leading zeros restored"))
        self.assertEqual(conv(" Ana.Silva@Example.COM ", Field("e", "email")).value, "ana.silva@example.com")
        self.assertIsNotNone(conv("ana at example", Field("e", "email")).issue)

    def test_required_and_nulls(self):
        self.assertIsNotNone(conv("N/A", Field("id", "id", required=True)).issue)
        self.assertEqual(conv("-", Field("p", "phone")).value, "")


class Names(unittest.TestCase):
    def test_smart_case(self):
        self.assertEqual(smart_case("MCDONALD"), "McDonald")
        self.assertEqual(smart_case("o'neill"), "O'Neill")
        self.assertEqual(smart_case("JEAN VAN DER BERG"), "Jean van der Berg")
        self.assertEqual(smart_case("DeShawn"), "DeShawn")  # mixed case is left alone

    def test_split(self):
        self.assertEqual(split_name("Smith, John")[:2], ("John", "Smith"))
        self.assertEqual(split_name("Dr. Maria de la Cruz")[:2], ("Maria", "de la Cruz"))
        self.assertEqual(split_name("JOHN Q PUBLIC JR")[:2], ("John Q", "Public"))
        self.assertIsNotNone(split_name("Cher")[2])


if __name__ == "__main__":
    unittest.main()
