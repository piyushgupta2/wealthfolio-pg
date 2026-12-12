import json
from datetime import date, datetime, time, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

from . import transport
from .observations import MarketPoint, market_value

UTC = timezone.utc

AMFI = "https://portal.amfiindia.com/spages/NAVAll.txt"

MFAPI = "https://api.mfapi.in/mf"

NAV_ZONE = ZoneInfo("Asia/Kolkata")


def mfapi_nav(row):
    day = datetime.strptime(row["date"], "%d-%m-%Y").date()
    return day, market_value(row["nav"])


def nav_point(key, day, value, source):
    observed = datetime.combine(day, time.min, NAV_ZONE).astimezone(UTC)
    return MarketPoint(key, value, day, observed, source)


def mfapi_scheme_rows(code, *, latest=False):
    path = f"{MFAPI}/{quote(code, safe='')}"
    result = transport.json_data(path + "/latest" if latest else path, None)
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
    rows = json.loads(transport.download(MFAPI + "/latest", limit=16_000_000))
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
    # The scheme endpoint is bounded by transport.download(); filter locally because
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
    for row in transport.download(AMFI, limit=7_000_000).decode("utf-8-sig").splitlines():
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


def nav_history(key, asset, start, end, *, provider="mfapi"):
    if provider == "mfapi":
        return mfapi_nav_history(key, asset, start, end)
    rows = transport.json_data("https://www.amfiindia.com/api/nav-history", {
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
