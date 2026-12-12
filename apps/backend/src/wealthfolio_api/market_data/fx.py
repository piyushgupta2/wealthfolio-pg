from datetime import date, datetime, time, timezone

from . import transport
from .observations import MarketPoint, market_value

UTC = timezone.utc

FRANKFURTER = "https://api.frankfurter.dev/v2/rates"


def fx_quotes(base, currencies, start=None, end=None):
    if not currencies:
        return []
    params = {"base": base, "quotes": ",".join(sorted(currencies))}
    if start is not None:
        params.update({"from": start, "to": end})
    rows = transport.json_data(FRANKFURTER, params)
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
