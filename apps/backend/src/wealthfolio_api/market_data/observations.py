from dataclasses import dataclass
from datetime import date, datetime

from ..ledger_models import exact_value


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
