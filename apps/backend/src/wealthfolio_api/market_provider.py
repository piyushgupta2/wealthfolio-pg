"""Bounded adapters for market data. Called only by the refresh command."""

import json
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, DecimalException, localcontext
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .market import MarketPoint, market_value

UTC = timezone.utc
TWELVE = "https://api.twelvedata.com"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
YAHOO_EXCHANGES = {
    "XNAS": {"NMS", "NGM", "NCM", "NAS"},
    "XNYS": {"NYQ"},
    "ARCX": {"PCX"},
    "XNSE": {"NSI"},
    "XBOM": {"BSE"},
}
YAHOO_SUFFIX = {"XNSE": ".NS", "XBOM": ".BO"}
FRANKFURTER = "https://api.frankfurter.dev/v2/rates"
AMFI = "https://portal.amfiindia.com/spages/NAVAll.txt"
MFAPI = "https://api.mfapi.in/mf"
NAV_ZONE = ZoneInfo("Asia/Kolkata")
VENUES = {
    "XNSE": ("Asia/Kolkata", time(9, 15), time(15, 30)),
    "XBOM": ("Asia/Kolkata", time(9, 15), time(15, 30)),
    "XNAS": ("America/New_York", time(9, 30), time(16)),
    "XNYS": ("America/New_York", time(9, 30), time(16)),
    "ARCX": ("America/New_York", time(9, 30), time(16)),
}


def eligible_day(day, holidays):
    return day.weekday() < 5 and day.isoformat() not in holidays


def last_trading_day(day, holidays):
    for _ in range(31):
        if eligible_day(day, holidays):
            return day
        day -= timedelta(days=1)
    raise ValueError("No trading day was configured in the last month.")


def quote_poll_seconds(now):
    if (os.getenv("WEALTHFOLIO_FX_PROVIDER", "frankfurter") == "twelve-data"
            and configured_key() and now.weekday() < 5):
        return 300
    for zone, opened, closed in VENUES.values():
        local = now.astimezone(ZoneInfo(zone))
        if local.weekday() < 5 and opened <= local.time() < closed:
            return 300
    return 3600


def download(url, params=None, headers=None, limit=2_000_000):
    if params:
        url += "?" + urlencode(params)
    request = Request(url)
    for name, value in (headers or {}).items():
        request.add_unredirected_header(name, value)
    with urlopen(request, timeout=8) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Market provider response exceeded the size limit.")
    return data


def json_data(url, params, headers=None):
    return json.loads(download(url, params, headers), parse_float=Decimal)


def twelve(resource, api_key, asset, params=None):
    query = {"symbol": asset["symbol"], "mic_code": asset["venue"], **(params or {})}
    payload = json_data(TWELVE + "/" + resource, query, {"Authorization": "apikey " + api_key})
    if not isinstance(payload, dict) or payload.get("status") == "error":
        raise ValueError("The equity provider rejected the request.")
    return payload


def equity_quote(key, asset, api_key):
    return parse_equity_quote(key, asset, twelve("quote", api_key, asset))


def parse_equity_quote(key, asset, payload):
    if payload.get("mic_code") != asset["venue"] or payload.get("currency") != asset["currency"]:
        raise ValueError("Equity venue or currency differs from the local instrument.")
    zone, _, _ = VENUES[asset["venue"]]
    observed = datetime.fromtimestamp(int(payload.get("last_quote_at") or payload["timestamp"]), UTC)
    day = observed.astimezone(ZoneInfo(zone)).date()
    return MarketPoint(key, market_value(str(payload["close"])), day, observed, "twelve-data")


def equity_history(key, asset, api_key, start, end):
    payload = twelve("time_series", api_key, asset, {
        "interval": "1day", "start_date": start, "end_date": end, "adjust": "none", "outputsize": 370,
    })
    return parse_equity_history(key, asset, payload, start, end)


def parse_equity_history(key, asset, payload, start, end):
    if payload["meta"].get("mic_code") != asset["venue"] or payload["meta"].get("currency") != asset["currency"]:
        raise ValueError("Equity venue or currency differs from the local instrument.")
    zone, _, close = VENUES[asset["venue"]]
    rows = []
    for value in payload["values"]:
        day = date.fromisoformat(value["datetime"])
        if start <= day <= end:
            observed = datetime.combine(day, close, ZoneInfo(zone)).astimezone(UTC)
            rows.append(MarketPoint(key, market_value(str(value["close"])), day, observed, "twelve-data"))
    return rows


def configured_equity_provider():
    provider = os.getenv("WEALTHFOLIO_EQUITY_PROVIDER", "yahoo-finance")
    if provider not in {"yahoo-finance", "twelve-data"}:
        raise ValueError("Choose yahoo-finance or twelve-data as the equity provider.")
    return provider


def yahoo_symbol(symbol, venue):
    suffix = YAHOO_SUFFIX.get(venue, "")
    if suffix:
        return symbol if symbol.endswith(suffix) else symbol + suffix
    return symbol.replace(".", "-")


def yahoo_chart(asset, params):
    venue = asset["venue"]
    symbol = yahoo_symbol(asset["symbol"], venue)
    payload = json_data(YAHOO + quote(symbol, safe=""), params, {"User-Agent": "Mozilla/5.0"})
    chart = payload["chart"]
    if chart.get("error") or not chart.get("result") or len(chart["result"]) != 1:
        raise ValueError("Yahoo Finance returned no usable chart data.")
    result = chart["result"][0]
    meta = result["meta"]
    if (meta.get("symbol") != symbol or meta.get("currency") != asset["currency"]
            or meta.get("exchangeName") not in YAHOO_EXCHANGES[venue]):
        raise ValueError("Yahoo Finance instrument, venue, or currency differs from the local instrument.")
    return result


def yahoo_quote(key, asset):
    meta = yahoo_chart(asset, {"range": "1d", "interval": "1d"})["meta"]
    observed = datetime.fromtimestamp(meta["regularMarketTime"], UTC)
    zone, _, _ = VENUES[asset["venue"]]
    day = observed.astimezone(ZoneInfo(zone)).date()
    price = format(Decimal(meta["regularMarketPrice"]), "f")
    return MarketPoint(key, market_value(price), day, observed, "yahoo-finance")


def yahoo_history(key, asset, start, end):
    name, _, close = VENUES[asset["venue"]]
    zone = ZoneInfo(name)

    def timestamp(day):
        return int(datetime.combine(day, time.min, zone).timestamp())

    # Yahoo adjusts older closes for subsequent splits. Request events through
    # the present, then reconstruct contemporaneous closes for ledger units.
    today = datetime.now(zone).date()
    result = yahoo_chart(asset, {
        "period1": timestamp(start), "period2": timestamp(max(end, today) + timedelta(days=1)),
        "interval": "1d", "events": "splits",
    })

    def trading_date(seconds):
        return datetime.fromtimestamp(seconds, zone).date()

    split_factors = []
    for event in result.get("events", {}).get("splits", {}).values():
        numerator, denominator = Decimal(event["numerator"]), Decimal(event["denominator"])
        if not numerator.is_finite() or not denominator.is_finite() or min(numerator, denominator) <= 0:
            raise ValueError("Yahoo Finance returned an invalid split ratio.")
        split_factors.append((trading_date(event["date"]), numerator, denominator))

    points = []
    closes = result["indicators"]["quote"][0]["close"]
    with localcontext() as context:
        context.prec = 80
        for seconds, value in zip(result["timestamp"], closes, strict=True):
            day = trading_date(seconds)
            if start <= day <= end and value is not None:
                price = Decimal(value)
                for split_day, numerator, denominator in split_factors:
                    if day < split_day:
                        price = price * numerator / denominator
                value = format(price, ".32f" if split_factors else "f")
                observed = datetime.combine(day, close, zone).astimezone(UTC)
                points.append(MarketPoint(key, market_value(value), day, observed, "yahoo-finance"))
    return points


def yahoo_batch(requests, day=None):
    points, failed = [], 0
    for key, asset in requests:
        try:
            rows = yahoo_history(key, asset, day, day) if day else [yahoo_quote(key, asset)]
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, DecimalException):
            rows = []
        points.extend(rows)
        failed += not rows
    return points, failed


def fx_quotes(base, currencies, start=None, end=None):
    if not currencies:
        return []
    params = {"base": base, "quotes": ",".join(sorted(currencies))}
    if start is not None:
        params.update({"from": start, "to": end})
    rows = json_data(FRANKFURTER, params)
    if not isinstance(rows, list):
        raise ValueError("FX provider returned invalid data.")
    points = []
    for row in rows:
        if row["base"] != base or row["quote"] not in currencies:
            continue
        day = date.fromisoformat(row["date"])
        if start and not start <= day <= end:
            continue
        # Frankfurter publishes a rate date without an observation timestamp.
        observed = datetime.combine(day, time.min, UTC)
        point = market_value(str(row["rate"]))
        points.append(MarketPoint(f"fx:{base}-{row['quote']}", point, day, observed, "frankfurter"))
    return points


def intraday_fx_quote(base, quote_currency, api_key):
    symbol = f"{base}/{quote_currency}"
    payload = json_data(
        TWELVE + "/exchange_rate",
        {"symbol": symbol},
        {"Authorization": "apikey " + api_key},
    )
    if not isinstance(payload, dict) or payload.get("status") == "error" or payload.get("symbol") != symbol:
        raise ValueError("FX provider returned an invalid currency pair.")
    observed = datetime.fromtimestamp(int(payload["timestamp"]), UTC)
    if observed > datetime.now(UTC) + timedelta(minutes=5):
        raise ValueError("FX provider returned a future observation.")
    return MarketPoint(f"fx:{base}-{quote_currency}", market_value(str(payload["rate"])),
                       observed.date(), observed, "twelve-data-fx")


def configured_nav_provider():
    provider = os.getenv("WEALTHFOLIO_NAV_PROVIDER", "mfapi")
    if provider not in {"mfapi", "amfi"}:
        raise ValueError("Choose mfapi or amfi as the Indian mutual fund provider.")
    return provider


def mfapi_nav(row):
    day = datetime.strptime(row["date"], "%d-%m-%Y").date()
    return day, market_value(row["nav"])


def nav_point(key, day, value, source):
    observed = datetime.combine(day, time.min, NAV_ZONE).astimezone(UTC)
    return MarketPoint(key, value, day, observed, source)


def mfapi_scheme_rows(code, *, latest=False):
    path = f"{MFAPI}/{quote(code, safe='')}"
    result = json_data(path + "/latest" if latest else path, None)
    meta = result.get("meta") if isinstance(result, dict) else None
    if (not isinstance(meta, dict) or str(meta.get("scheme_code")) != code
            or result.get("status") != "SUCCESS" or not isinstance(result.get("data"), list)):
        raise ValueError("MFAPI returned an invalid response for the requested scheme.")
    return result["data"]


def mfapi_latest_rows(schemes):
    if len(schemes) <= 8:
        for code in sorted(schemes):
            try:
                for row in mfapi_scheme_rows(code, latest=True):
                    yield code, row
            except (OSError, KeyError, ValueError, TypeError):
                continue
        return

    # The bulk feed is over 11 MB. Use it only when it replaces many requests.
    rows = json.loads(download(MFAPI + "/latest", limit=16_000_000))
    if not isinstance(rows, list):
        raise ValueError("MFAPI returned an invalid latest NAV response.")
    for row in rows:
        if isinstance(row, dict) and (code := str(row.get("schemeCode"))) in schemes:
            yield code, row


def mfapi_nav_quotes(targets):
    if not targets:
        return []
    schemes = {asset["symbol"] for asset in targets.values()}
    today, latest = datetime.now(NAV_ZONE).date(), {}
    for code, row in mfapi_latest_rows(schemes):
        try:
            day, value = mfapi_nav(row)
        except (KeyError, ValueError, TypeError):
            continue
        previous = latest.get(code)
        if day <= today and (previous is None or day > previous[0]):
            latest[code] = (day, value)
    return [
        nav_point(key, *latest[asset["symbol"]], "mfapi")
        for key, asset in targets.items() if asset["symbol"] in latest
    ]


def mfapi_nav_history(key, asset, start, end):
    # The scheme endpoint is bounded by download(); filter locally because
    # MFAPI's date-filtered endpoint can time out for otherwise available data.
    rows = mfapi_scheme_rows(asset["symbol"])
    points = {}
    for row in rows:
        try:
            day, value = mfapi_nav(row)
        except (KeyError, ValueError, TypeError):
            continue
        if start <= day <= end:
            points[day] = nav_point(key, day, value, "mfapi")
    return [points[day] for day in sorted(points)]


def nav_quotes(targets, *, provider="mfapi"):
    if provider == "mfapi":
        return mfapi_nav_quotes(targets)
    if not targets:
        return []
    code_to_keys = {}
    for key, asset in targets.items():
        code_to_keys.setdefault(asset["symbol"], []).append(key)
    points = []
    for row in download(AMFI, limit=7_000_000).decode("utf-8-sig").splitlines():
        columns = row.split(";")
        if len(columns) < 6 or columns[0] not in code_to_keys:
            continue
        try:
            day = datetime.strptime(columns[5].strip(), "%d-%b-%Y").date()
            price = market_value(columns[4].strip())
        except ValueError:
            continue
        for key in code_to_keys[columns[0]]:
            points.append(nav_point(key, day, price, "amfi"))
    return points


def configured_key():
    return os.getenv("WEALTHFOLIO_TWELVEDATA_KEY", "")


def nav_history(key, asset, start, end, *, provider="mfapi"):
    if provider == "mfapi":
        return mfapi_nav_history(key, asset, start, end)
    rows = json_data("https://www.amfiindia.com/api/nav-history", {
        "query_type": "historical_period", "sd_id": asset["symbol"],
        "from_date": start, "to_date": end,
    })
    if rows.get("message") == "No records to display":
        return []
    if rows.get("error") or not rows.get("data"):
        raise ValueError("The NAV provider rejected the history request.")
    points = []
    for group in rows["data"]["nav_groups"]:
        for row in group["historical_records"]:
            day = date.fromisoformat(row["date"])
            if start <= day <= end and row["nav"] is not None:
                points.append(nav_point(key, day, market_value(str(row["nav"])), "amfi"))
    return points


def equity_batch(api_key, requests, day=None):
    asset = requests[0][1]
    if len(requests) == 1:
        key = requests[0][0]
        try:
            if day:
                points = equity_history(key, asset, api_key, day, day)
                return points, int(not points)
            return [equity_quote(key, asset, api_key)], 0
        except (OSError, ValueError, KeyError, TypeError):
            return [], 1

    params = {"interval": "1day", "start_date": day, "end_date": day,
              "adjust": "none", "outputsize": 5} if day else {}
    symbols = ",".join(item["symbol"] for _, item in requests)
    try:
        results = twelve("time_series" if day else "quote", api_key, asset | {"symbol": symbols}, params)
    except (OSError, ValueError, KeyError, TypeError):
        return [], len(requests)

    points, failed = [], 0
    for key, item in requests:
        try:
            row = results[item["symbol"]]
            if day:
                group = parse_equity_history(key, item, row, day, day)
                points.extend(group)
                failed += not bool(group)
            else:
                points.append(parse_equity_quote(key, item, row))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            failed += 1
    return points, failed
