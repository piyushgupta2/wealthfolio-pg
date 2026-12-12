from dataclasses import dataclass
from datetime import date, datetime, timezone

from ..ledger_models import exact_value


def preferred_fx_point(candidates):
    """Prefer the newest effective date and give manual observations priority within that date.

    Use the pair key to break exact ties consistently in both conversion directions.
    """
    return max(
        ((key, point) for key, point in candidates if point),
        key=lambda item: (
            item[1]["day"],
            item[1].get("source") == "manual",
            item[1].get("observed_at") or datetime.min.replace(tzinfo=timezone.utc),
            item[0],
        ),
        default=(None, None),
    )


def market_value(value):
    value = exact_value(value)
    if value.startswith("-") or value == "0":
        raise ValueError("A market price or exchange rate must be positive.")
    return value


@dataclass(frozen=True)
class MarketPoint:
    key: str
    value: str
    day: date
    observed_at: datetime
    source: str

    def record(self):
        return {
            "value": market_value(self.value), "day": self.day.isoformat(),
            "observed_at": self.observed_at, "source": self.source,
        }
