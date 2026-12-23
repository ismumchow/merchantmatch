import pytest

from enrichment.normalizer import normalize

CASES = [
    # raw, text, city, state
    ("SQ *BLUE BOTTLE COF 4155551234 CA", "BLUE BOTTLE COF", None, "CA"),
    ("SQ *BLUE BOTTLE COF SAN FRANCISCO CA", "BLUE BOTTLE COF", "SAN FRANCISCO", "CA"),
    ("AMZN Mktp US*2K4FJ8", "AMAZON", None, None),
    ("AMAZON.COM*1A2B3C4D5 AMZN.COM/BILL WA", "AMAZON", None, "WA"),
    ("UBER *TRIP HELP.UBER.COM", "UBER TRIP", None, None),
    ("UBER *EATS", "UBER EATS", None, None),
    ("DD *DOORDASH CHIPOTLE 855-431-0459 CA", "DOORDASH CHIPOTLE", None, "CA"),
    ("TST* JOES PIZZA #123 NEW YORK NY", "JOES PIZZA", "NEW YORK", "NY"),
    ("PAYPAL *SPOTIFY 4029357733", "SPOTIFY", None, None),
    ("APPLE.COM/BILL 866-712-7753 CA", "APPLE", None, "CA"),
    ("NETFLIX.COM", "NETFLIX", None, None),
    ("7-ELEVEN 32784 BROOKLYN NY", "7-ELEVEN", "BROOKLYN", "NY"),
    ("MOTEL 6 #1234 AUSTIN TX", "MOTEL 6", "AUSTIN", "TX"),
    ("TRADER JOE'S #552 QPS BROOKLYN NY", "TRADER JOE'S QPS", "BROOKLYN", "NY"),
    ("WHOLEFDS MKT 10258 NEW YORK NY", "WHOLEFDS MKT", "NEW YORK", "NY"),
    ("CAFÉ MÜNCHEN NY", "CAFE MUNCHEN", None, "NY"),
    ("#1234 4155551234 CA", "", None, "CA"),
    ("   ", "", None, None),
    ("MCDONALD'S F12345 CHICAGO IL", "MCDONALD'S", "CHICAGO", "IL"),
    ("GOOGLE *YouTubePremium g.co/helppay#", "GOOGLE YOUTUBEPREMIUM", None, None),
    ("Audible*AB12CD3EF", "AUDIBLE", None, None),
    ("UBER* PENDING", "UBER PENDING", None, None),
    ("ATT*BILL PAYMENT 800-288-2020 TX", "ATT BILL PAYMENT", None, "TX"),
    ("INSTACART HTTPSINSTACAR CA", "INSTACART", None, "CA"),
    ("PAYPAL *UBER *TRIP", "UBER TRIP", None, None),
    ("BESTBUYCOM806543210987 888-237-8289 MN", "BESTBUYCOM", None, "MN"),
    ("AMERICAN AIR0012345678901 FORT WORTH TX", "AMERICAN AIR", "FORT WORTH", "TX"),
    ("EBAY O*12-34567-89012", "EBAY O", None, None),
    ("SHELL OIL 57444323105 BROOKLYN NY", "SHELL OIL", "BROOKLYN", "NY"),
    ("BJØRN ßAKERY 東京 NY", "BJORN SSAKERY", None, "NY"),
    ("ÆBLESKIVER ŒUF ŁÓDŹ", "AEBLESKIVER OEUF LODZ", None, None),
    ("JOES PIZZA NEW YORK NY 10001", "JOES PIZZA", "NEW YORK", "NY"),
    ("JOES PIZZA NY 12345", "JOES PIZZA", None, "NY"),
    ("TARGET 00012345 BROOKLYN NY 11201-1234", "TARGET", "BROOKLYN", "NY"),
]


@pytest.mark.parametrize("raw,text,city,state", CASES)
def test_normalize(raw, text, city, state):
    n = normalize(raw)
    assert (n.text, n.city, n.state) == (text, city, state)


def test_tokens_removed_records_what_was_stripped():
    n = normalize("SQ *BLUE BOTTLE COF 4155551234 CA")
    assert "SQ *" in n.tokens_removed
    assert "4155551234" in n.tokens_removed
    assert "CA" in n.tokens_removed
