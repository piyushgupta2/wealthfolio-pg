import json

from wealthfolio_api.asset_logos import saved_logo_url, yahoo_logo_quote


URL = "https://s.yimg.com/lg/logos/US0378331005/light/e6076f58.png"


def quote_page(rows):
    body = json.dumps({"quoteResponse": {"result": rows}})
    envelope = json.dumps({"status": 200, "body": body})
    return (
        '<script data-sveltekit-fetched data-url="https://query1.finance.yahoo.com/v7/finance/quote?symbols=AAPL">'
        + envelope + "</script>"
    ).encode()


def test_saves_only_valid_logo_fields_for_the_exact_instrument():
    valid = {"symbol": "AAPL", "exchange": "NMS", "currency": "USD", "companyLogoUrl": URL}
    page = quote_page([
        valid | {"symbol": "MSFT"},
        valid | {"exchange": "NYQ"},
        valid | {"exchange": {}},
        valid | {"logoUrl": "https://example.test/logo.png", "companyLogoUrl": None},
        valid | {"logoUrl": URL, "regularMarketPrice": 240},
    ])
    fields = yahoo_logo_quote(page, "AAPL", {"NMS"}, "USD")
    assert fields == valid | {"logoUrl": URL}
    assert saved_logo_url({"yahoo_quote": valid}) == URL
    assert yahoo_logo_quote(page, "AAPL", {"NSI"}, "USD") is None
    assert yahoo_logo_quote(page, "AAPL", {"NMS"}, "INR") is None
