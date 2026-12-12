from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import transport
from .calendar import VENUES
from .observations import MarketPoint, market_value

UTC = timezone.utc

TWELVE = "https://api.twelvedata.com"


def twelve(resource, api_key, asset, params=None):
    query = {"symbol": asset["symbol"], "mic_code": asset["venue"], **(params or {})}
    payload = transport.json_data(TWELVE + "/" + resource, query, {"Authorization": "apikey " + api_key})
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


def intraday_fx_quote(base, quote_currency, api_key):
    symbol = f"{base}/{quote_currency}"
    payload = transport.json_data(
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
