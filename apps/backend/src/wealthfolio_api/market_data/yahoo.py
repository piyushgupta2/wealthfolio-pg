from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, DecimalException, localcontext
from urllib.parse import quote
from zoneinfo import ZoneInfo

from . import transport
from .calendar import VENUES
from .observations import MarketPoint, market_value

UTC = timezone.utc

YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"

YAHOO_EXCHANGES = {
    "XNAS": {"NMS", "NGM", "NCM", "NAS"},
    "XNYS": {"NYQ"},
    "ARCX": {"PCX"},
    "XNSE": {"NSI"},
    "XBOM": {"BSE"},
}

YAHOO_SUFFIX = {"XNSE": ".NS", "XBOM": ".BO"}


def yahoo_symbol(symbol, venue):
    suffix = YAHOO_SUFFIX.get(venue, "")
    if suffix:
        return symbol if symbol.endswith(suffix) else symbol + suffix
    return symbol.replace(".", "-")


def yahoo_chart(asset, params):
    venue = asset["venue"]
    symbol = yahoo_symbol(asset["symbol"], venue)
    payload = transport.json_data(YAHOO + quote(symbol, safe=""), params, {"User-Agent": "Mozilla/5.0"})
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


# @covers AC-MARKET-10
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
