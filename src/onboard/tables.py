"""Reference tables: countries, US states, and the words people use for common fields."""

from __future__ import annotations

# ISO 3166-1 alpha-2 code -> names and common spellings (lower case, punctuation removed when matching).
COUNTRIES: dict[str, tuple[str, ...]] = {
    "US": ("united states", "united states of america", "usa", "us", "u s", "u s a", "america", "states"),
    "CA": ("canada", "can"),
    "MX": ("mexico", "mex", "méxico"),
    "GB": ("united kingdom", "uk", "u k", "great britain", "britain", "gbr", "england", "scotland", "wales",
           "northern ireland"),
    "IE": ("ireland", "irl", "eire"),
    "DE": ("germany", "deutschland", "deu", "ger"),
    "FR": ("france", "fra"),
    "ES": ("spain", "españa", "espana", "esp"),
    "IT": ("italy", "italia", "ita"),
    "PT": ("portugal", "prt"),
    "NL": ("netherlands", "the netherlands", "holland", "nld"),
    "BE": ("belgium", "belgique", "belgië", "bel"),
    "CH": ("switzerland", "schweiz", "suisse", "che"),
    "AT": ("austria", "österreich", "osterreich", "aut"),
    "SE": ("sweden", "sverige", "swe"),
    "NO": ("norway", "norge", "nor"),
    "DK": ("denmark", "danmark", "dnk"),
    "FI": ("finland", "suomi", "fin"),
    "PL": ("poland", "polska", "pol"),
    "CZ": ("czech republic", "czechia", "cze"),
    "GR": ("greece", "grc"),
    "TR": ("turkey", "türkiye", "turkiye", "tur"),
    "IL": ("israel", "isr"),
    "AE": ("united arab emirates", "uae", "are"),
    "SA": ("saudi arabia", "ksa", "sau"),
    "IN": ("india", "ind"),
    "PK": ("pakistan", "pak"),
    "CN": ("china", "prc", "chn"),
    "JP": ("japan", "jpn"),
    "KR": ("south korea", "korea", "republic of korea", "kor"),
    "SG": ("singapore", "sgp"),
    "AU": ("australia", "aus"),
    "NZ": ("new zealand", "nzl"),
    "BR": ("brazil", "brasil", "bra"),
    "AR": ("argentina", "arg"),
    "CL": ("chile", "chl"),
    "CO": ("colombia", "col"),
    "ZA": ("south africa", "zaf", "rsa"),
    "NG": ("nigeria", "nga"),
    "EG": ("egypt", "egy"),
    "KE": ("kenya", "ken"),
    "PH": ("philippines", "phl"),
    "ID": ("indonesia", "idn"),
    "MY": ("malaysia", "mys"),
    "TH": ("thailand", "tha"),
    "VN": ("vietnam", "viet nam", "vnm"),
}

# Country calling codes for the countries above, for phone numbers written without one.
CALLING: dict[str, str] = {
    "US": "1", "CA": "1", "MX": "52", "GB": "44", "IE": "353", "DE": "49", "FR": "33", "ES": "34", "IT": "39",
    "PT": "351", "NL": "31", "BE": "32", "CH": "41", "AT": "43", "SE": "46", "NO": "47", "DK": "45", "FI": "358",
    "PL": "48", "CZ": "420", "GR": "30", "TR": "90", "IL": "972", "AE": "971", "SA": "966", "IN": "91",
    "PK": "92", "CN": "86", "JP": "81", "KR": "82", "SG": "65", "AU": "61", "NZ": "64", "BR": "55", "AR": "54",
    "CL": "56", "CO": "57", "ZA": "27", "NG": "234", "EG": "20", "KE": "254", "PH": "63", "ID": "62",
    "MY": "60", "TH": "66", "VN": "84",
}

US_STATES: dict[str, tuple[str, ...]] = {
    "AL": ("alabama", "ala"), "AK": ("alaska",), "AZ": ("arizona", "ariz"), "AR": ("arkansas", "ark"),
    "CA": ("california", "calif", "cal"), "CO": ("colorado", "colo"), "CT": ("connecticut", "conn"),
    "DE": ("delaware", "del"), "DC": ("district of columbia", "washington dc", "d c"), "FL": ("florida", "fla"),
    "GA": ("georgia",), "HI": ("hawaii",), "ID": ("idaho",), "IL": ("illinois", "ill"), "IN": ("indiana", "ind"),
    "IA": ("iowa",), "KS": ("kansas", "kan"), "KY": ("kentucky", "ky"), "LA": ("louisiana",), "ME": ("maine",),
    "MD": ("maryland", "md"), "MA": ("massachusetts", "mass"), "MI": ("michigan", "mich"),
    "MN": ("minnesota", "minn"), "MS": ("mississippi", "miss"), "MO": ("missouri",), "MT": ("montana", "mont"),
    "NE": ("nebraska", "neb", "nebr"), "NV": ("nevada", "nev"), "NH": ("new hampshire",), "NJ": ("new jersey",),
    "NM": ("new mexico", "n mex"), "NY": ("new york",), "NC": ("north carolina",), "ND": ("north dakota", "n dak"),
    "OH": ("ohio",), "OK": ("oklahoma", "okla"), "OR": ("oregon", "ore"), "PA": ("pennsylvania", "penn", "penna"),
    "RI": ("rhode island",), "SC": ("south carolina",), "SD": ("south dakota", "s dak"), "TN": ("tennessee", "tenn"),
    "TX": ("texas", "tex"), "UT": ("utah",), "VT": ("vermont",), "VA": ("virginia",), "WA": ("washington", "wash"),
    "WV": ("west virginia", "w va"), "WI": ("wisconsin", "wis", "wisc"), "WY": ("wyoming", "wyo"),
    "PR": ("puerto rico",),
}

# Abbreviations seen in column headers, expanded before matching.
HEADER_WORDS: dict[str, str] = {
    "dob": "date of birth", "bday": "birthday", "tel": "phone", "telephone": "phone", "ph": "phone",
    "mob": "mobile", "cell": "mobile", "amt": "amount", "cust": "customer", "custid": "customer id",
    "no": "number", "num": "number", "nbr": "number", "#": "number", "addr": "address", "zip": "postal code",
    "zipcode": "postal code", "postcode": "postal code", "ltv": "lifetime value", "clv": "lifetime value",
    "fname": "first name", "lname": "last name", "firstname": "first name", "lastname": "last name",
    "surname": "last name", "forename": "first name", "given": "first", "family": "last", "e-mail": "email",
    "mail": "email", "st": "state", "prov": "province", "ctry": "country", "cntry": "country", "dt": "date",
    "id": "id", "ref": "reference", "acct": "account", "qty": "quantity", "desc": "description",
    "optin": "opt in", "subscribed": "opt in", "consent": "opt in", "stat": "status",
    "client": "customer", "member": "customer", "account": "customer", "patron": "customer",
    "town": "city", "municipality": "city",
}

# Words that hint at a type, used to break ties between columns that hold the same kind of values.
TYPE_WORDS: dict[str, tuple[str, ...]] = {
    "email": ("email", "mail"),
    "phone": ("phone", "mobile", "contact number", "tel"),
    "date": ("date", "day", "since", "joined", "created", "birth", "born", "dob", "signup", "registered"),
    "money": ("value", "amount", "spend", "revenue", "total", "balance", "price", "ltv", "sales"),
    "boolean": ("opt", "subscribed", "consent", "flag", "is", "has", "active", "newsletter"),
    "country": ("country", "nation", "ctry"),
    "us_state": ("state", "province", "region", "st"),
    "postal_code": ("zip", "postal", "postcode", "post code"),
    "first_name": ("first", "given", "forename"),
    "last_name": ("last", "surname", "family"),
    "full_name": ("name", "customer", "contact", "client", "full name"),
    "city": ("city", "town", "locality"),
    "id": ("id", "number", "reference", "key", "code"),
}

NAME_PARTICLES = {"van", "von", "der", "den", "de", "da", "del", "della", "di", "du", "la", "le", "bin", "al", "dos", "st"}
NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof", "sir", "mx"}
NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "md", "esq"}

NULLS = {"", "n/a", "na", "null", "none", "nil", "-", "--", "?", "unknown", "#n/a", "nan", "(blank)"}
