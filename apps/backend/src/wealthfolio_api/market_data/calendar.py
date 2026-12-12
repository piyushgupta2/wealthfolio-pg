import os
from datetime import time, timedelta
from zoneinfo import ZoneInfo

from .config import configured_key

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
