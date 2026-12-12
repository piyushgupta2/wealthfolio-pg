"""Return mathematics for version-pinned daily closes and dated external flows."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, DecimalException, InvalidOperation, localcontext

from .holdings import ONE, ZERO, number, scalar
from .return_roots import has_unique_positive_root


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
    coefficients = {span: first.net_worth, 0: -last.net_worth}
    for day in days[1:]:
        remaining = (last.day - day.day).days
        if day.inflow:
            coefficients[remaining + 1] = coefficients.get(remaining + 1, ZERO) + day.inflow
        if day.outflow:
            coefficients[remaining] = coefficients.get(remaining, ZERO) - day.outflow
    terms = sorted((power, value) for power, value in coefficients.items() if value)
    if not any(amount > ZERO for _, amount in terms):
        return None
    if last.net_worth == ZERO and all(amount > ZERO for _, amount in terms):
        return -ONE
    if not has_unique_positive_root(terms):
        return None
    if len(terms) == 2 and terms[0][0] == 0 and terms[1][0] == span and terms[1][1] > ZERO:
        return -terms[0][1] / terms[1][1] - ONE
    if sum((value for _, value in terms), ZERO) == ZERO:
        return ZERO

    with localcontext() as context:
        context.prec = 34
        exponents = [(Decimal(power) / span, value) for power, value in terms]

        def residual(log):
            return sum((amount * (log * exponent).exp() for exponent, amount in exponents), ZERO)

        low, high = Decimal(-16), Decimal(16)
        if residual(low) > ZERO or residual(high) < ZERO:
            return None
        for _ in range(44):
            middle = (low + high) / 2
            if residual(middle) >= ZERO:
                high = middle
            else:
                low = middle
        return ((low + high) / 2).exp() - ONE


def annualized_money_weighted(days):
    """Solve dated cash flows for an annual return when the root is unique."""
    if len(days) < 2 or days[0].net_worth is None or days[-1].net_worth is None:
        return None
    if days[-1].net_worth < ZERO or not all(day.available for day in days[1:]):
        return None
    flows = {days[0].day: -days[0].net_worth}
    for day in days[1:]:
        flows[day.day] = flows.get(day.day, ZERO) + day.outflow - day.inflow
    flows[days[-1].day] += days[-1].net_worth
    terms = [(day, value) for day, value in sorted(flows.items()) if value]
    if days[-1].net_worth == ZERO and terms and all(value < ZERO for _, value in terms):
        return -ONE
    if len(terms) < 2 or terms[0][1] >= ZERO or terms[-1][1] <= ZERO:
        return None
    origin = terms[0][0]
    cash_flows = [((day - origin).days, value) for day, value in terms]
    if not has_unique_positive_root(cash_flows):
        return None
    with localcontext() as context:
        context.prec = 34

        def present_value(log_rate):
            return sum((value * (-log_rate * Decimal(days) / 365).exp()
                        for days, value in cash_flows), ZERO)

        low, high = Decimal(-16), Decimal(16)
        try:
            if sum((value for _, value in terms), ZERO) == ZERO:
                return ZERO
            if present_value(low) <= ZERO or present_value(high) >= ZERO:
                return None
            for _ in range(80):
                middle = (low + high) / 2
                if present_value(middle) > ZERO:
                    low = middle
                else:
                    high = middle
            return ((low + high) / 2).exp() - ONE
        except (DecimalException, OverflowError):
            return None


def measure(days, *, sample=True, include_xirr=False):
    if not days:
        return {"gain": None, "twr": None, "mwr": None, "xirr": None, "income": None, "realized": None,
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
    cumulative_flow = ZERO
    flows_available = True
    series = [{"day": days[0].day, "net_worth": scalar(opening), "twr": "0" if opening is not None else None,
               "gain": "0" if opening is not None else None}]
    for before, after in zip(days, days[1:]):
        prev, current = before.net_worth, after.net_worth
        flows_available = flows_available and after.available
        cumulative_flow += after.inflow - after.outflow
        cumulative_gain = (
            current - opening - cumulative_flow
            if current is not None and opening is not None and flows_available else None
        )
        if prev is None or current is None:
            notes.add("unavailable_valuation")
            valid = False
        elif not after.available:
            valid = False
        elif prev < ZERO or current < ZERO:
            if started or prev > ZERO or after.inflow > ZERO:
                notes.add("negative_return_base")
                valid = False
        elif valid:
            opening_capital = prev + after.inflow
            if opening_capital > ZERO:
                factor *= (current + after.outflow) / opening_capital
                started = True
        series.append({"day": after.day, "net_worth": scalar(current), "gain": scalar(cumulative_gain),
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
            "xirr": scalar(annualized_money_weighted(days)) if include_xirr else None,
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
        out.append(next((row for row in bucket if row["net_worth"] is None or
                         ("gain" in row and row["gain"] is None)), bucket[-1]))
    return [*out, series[-1]]
