"""Return mathematics for version-pinned daily closes and dated external flows."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext

from .holdings import ONE, ZERO, number, scalar


@dataclass
class Day:
    day: date
    net_worth: Decimal | None = ZERO
    inflow: Decimal = ZERO
    outflow: Decimal = ZERO
    income: Decimal | None = ZERO
    realized: Decimal | None = ZERO
    available: bool = True
    statuses: set[str] = field(default_factory=set)
    account_count: int = 0

    def merge(self, row, scope):
        self.account_count += 1
        self.statuses.update(row.get("status", []))
        worth = self.net_worth
        for item in [row.get("net_worth"), *(value for other, value in row.get("transit", {}).items() if other in scope)]:
            worth = None if item is None or worth is None else worth + number(item)
        self.net_worth = worth
        if "flows" not in row:
            self.available = False
            self.statuses.add("rebuild_for_dated_flows")
        else:
            for flow in row["flows"]:
                if flow.get("other") in scope:
                    continue
                amount = number(flow["value"])
                if amount is None:
                    self.available = False
                    continue
                self.inflow += max(amount, ZERO)
                self.outflow += max(-amount, ZERO)
        for name, key in (("income", "daily_income"), ("realized", "daily_realized")):
            old, new = getattr(self, name), row.get(key)
            setattr(self, name, None if old is None or new is None else old + number(new))


def money_weighted(days):
    first, last = days[0], days[-1]
    span = (last.day - first.day).days
    if span < 1 or first.net_worth is None or last.net_worth is None or last.net_worth < ZERO:
        return None
    terms = [(ONE, first.net_worth)] if first.net_worth else []
    for day in days[1:]:
        remaining = Decimal((last.day - day.day).days) / span
        if day.inflow:
            terms.append((remaining + ONE / span, day.inflow))
        if day.outflow:
            terms.append((remaining, -day.outflow))
    if not any(amount > ZERO for _, amount in terms):
        return None
    if last.net_worth == ZERO and all(amount >= ZERO for _, amount in terms):
        return -ONE
    if len(terms) == 1 and terms[0][0] == ONE:
        return last.net_worth / terms[0][1] - ONE
    # Bounded root in log-growth space. Return unavailable for an unbracketed or
    # locally non-increasing cash schedule.
    with localcontext() as context:
        context.prec = 34
        def residual(log):
            return sum((amount * (log * exponent).exp() for exponent, amount in terms), ZERO) - last.net_worth

        low, high = Decimal(-16), Decimal(16)
        if residual(low) > ZERO or residual(high) < ZERO:
            return None
        for _ in range(44):
            middle = (low + high) / 2
            if residual(middle) >= ZERO:
                high = middle
            else:
                low = middle
        log = (low + high) / 2
        result = log.exp() - ONE
        if residual(log + Decimal("0.000001")) <= residual(log - Decimal("0.000001")):
            return None
        return result


def measure(days, *, sample=True):
    if not days:
        return {"gain": None, "twr": None, "mwr": None, "income": None, "realized": None,
                "opening_value": None, "closing_value": None, "net_flows": None, "notes": [],
                "series": [], "monthly_income": []}
    notes = {status for row in days for status in row.statuses if status in {
        "carried_price", "carried_fx", "missing_observation", "missing_price", "missing_fx",
        "unpaired_transfer", "transfer_missing_source_units", "missing_account_valuation", "rebuild_for_dated_flows",
    }}
    income_by_month = {}
    for row in days[1:]:
        month = row.day.strftime("%Y-%m")
        previous = income_by_month.get(month, ZERO)
        income_by_month[month] = None if row.income is None or previous is None else previous + row.income
    opening, closing = days[0].net_worth, days[-1].net_worth
    known_flows = all(row.available for row in days[1:])
    flow = sum((row.inflow - row.outflow for row in days[1:]), ZERO) if known_flows else None
    if not known_flows:
        notes.add("unavailable_external_flows")
    gain = closing - opening - flow if closing is not None and opening is not None and flow is not None else None
    factor, started, valid = ONE, False, True
    series = [{"day": days[0].day, "net_worth": scalar(opening), "twr": "0" if opening is not None else None}]
    for before, after in zip(days, days[1:]):
        prev, current = before.net_worth, after.net_worth
        if prev is None or current is None:
            notes.add("unavailable_valuation")
            valid = False
        elif not after.available:
            valid = False
        elif (started or prev > ZERO) and (prev < ZERO or current < ZERO):
            notes.add("negative_return_base")
            valid = False
        elif prev > ZERO:
            denominator = prev + after.inflow
            numerator = current + after.outflow
            if numerator < ZERO:
                notes.add("negative_return_base")
                valid = False
            elif valid and denominator >= ONE:
                factor *= numerator / denominator
                started = True
        series.append({"day": after.day, "net_worth": scalar(current),
                       "twr": scalar(factor - ONE) if started and valid else None})
    if not started:
        notes.add("insufficient_funded_closes")
    mwr = None
    if known_flows and opening is not None and closing is not None:
        try:
            mwr = money_weighted(days)
        except (InvalidOperation, OverflowError):
            mwr = None
    if mwr is None:
        notes.add("money_weighted_return_unavailable")

    def activity_total(field):
        values = [getattr(row, field) for row in days[1:]]
        return None if any(value is None for value in values) else scalar(sum(values, ZERO))

    return {"opening_value": scalar(opening), "closing_value": scalar(closing),
            "net_flows": scalar(flow), "gain": scalar(gain),
            "twr": scalar(factor - ONE) if started and valid else None, "mwr": scalar(mwr),
            "income": activity_total("income"), "realized": activity_total("realized"),
            "notes": sorted(notes), "series": downsample(series) if sample else series,
            "monthly_income": [{"month": key, "value": scalar(value)} for key, value in income_by_month.items()]}


def downsample(series, maximum=240):
    if len(series) <= maximum:
        return series
    out = [series[0]]
    middle = series[1:-1]
    for index in range(maximum - 2):
        first = index * len(middle) // (maximum - 2)
        last = (index + 1) * len(middle) // (maximum - 2)
        bucket = middle[first:last]
        out.append(next((row for row in bucket if row["net_worth"] is None), bucket[-1]))
    return [*out, series[-1]]
