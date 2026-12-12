from datetime import date

from ..holdings import ONE, ZERO, number, scalar
from ..market_data.observations import preferred_fx_point
from ..performance import Day


def point_is_current(point, as_of, published_at=None):
    if not point:
        return False
    if point["day"] >= as_of:
        return True
    return bool(
        published_at and point.get("source") in {"yahoo-finance", "twelve-data", "twelve-data-fx"}
        and point.get("observed_at") and point["observed_at"] >= published_at
    )


def live_fx_point(points, base, currency, as_of, published_at=None):
    """Choose a current rate when available and retain stale provenance for Data health."""
    candidates = [(key, points.get(key)) for key in (f"fx:{base}-{currency}", f"fx:{currency}-{base}")]
    current = [item for item in candidates if point_is_current(item[1], as_of, published_at)]
    return preferred_fx_point(current or candidates)


def live_rate(points, base, currency, as_of, published_at=None):
    if currency == base:
        return ONE, None
    if not currency:
        return None, None
    key, point = live_fx_point(points, base, currency, as_of, published_at)
    if not point_is_current(point, as_of, published_at):
        return None, None
    rate = number(point["value"])
    return (ONE / rate if key == f"fx:{base}-{currency}" else rate), point.get("observed_at")


def total_or_unknown(values):
    return sum(values, ZERO) if all(value is not None for value in values) else None


def net_worth_totals(accounts, indicative, standalone):
    """Combine one published account scope and its standalone balance."""
    account_ids = {row["account_id"] for row in accounts}
    published = Day(date.min)
    for account in accounts:
        published.merge(account["summary"], account_ids)
    estimated_accounts = number(indicative) if accounts else ZERO
    estimated = total_or_unknown([estimated_accounts, standalone])
    complete = total_or_unknown([published.net_worth, standalone])
    change = estimated - complete if estimated is not None and complete is not None else None
    return scalar(estimated), scalar(complete), scalar(change)


def allocation_data(accounts, holdings, base, points, as_of, published_at=None):
    aggregate, labels, kinds = {}, {}, {}
    notes = set()
    timestamps = []
    live = ZERO
    complete = bool(accounts)

    def record(key, name, kind, value):
        old = aggregate.get(key, ZERO)
        aggregate[key] = None if old is None or value is None else old + value
        labels[key] = name
        kinds[key] = kind

    def add_live(value, rate, rate_time=None, price_time=None):
        nonlocal live, complete
        if value is None or rate is None:
            complete = False
        else:
            live += value * rate
            timestamps.extend(when for when in (rate_time, price_time) if when)

    for account in accounts:
        cash = account.get("cash", {})
        if cash:
            record("cash", "Cash", "Cash", number(account.get("cash_base")))
            live_cash = [(number(value), *live_rate(points, base, currency, as_of, published_at))
                         for currency, value in cash.items() if number(value)]
            if any(rate is None for _, rate, _ in live_cash):
                add_live(number(account.get("cash_base")), ONE)
                notes.add("published_values_used_for_some_cash")
            else:
                for value, rate, quoted in live_cash:
                    add_live(value, rate, quoted)
    for holding in holdings:
        key = holding["asset_id"]
        if holding.get("excluded"):
            continue
        mark = points.get("price:" + key)
        record(key, holding["symbol"], holding.get("kind", "Other"), number(holding.get("base_value")))
        rate, rated_at = live_rate(points, base, holding["currency"], as_of, published_at)
        if point_is_current(mark, as_of, published_at) and rate is not None:
            value = number(mark["value"]) * number(holding["quantity"]) * number(holding.get("multiplier", "1"))
            add_live(value, rate, rated_at, mark["observed_at"])
        else:
            value = number(holding.get("base_value"))
            add_live(value, ONE)
            notes.add("published_values_used_for_some_positions")
    for account in accounts:
        summary = account["summary"]
        if summary["net_worth"] is None and not account.get("cash") and "missing_observation" in summary["status"]:
            complete = False
    scoped = {account["account_id"] for account in accounts}
    for account in accounts:
        transit = account["summary"].get("transit", {})
        for other, value in transit.items():
            if other in scoped:
                amount = number(value)
                record("in_transit", "In transit", "In transit", amount)
                add_live(amount, ONE)
                notes.add("in_transit_value_carried")
    if not complete:
        notes.add("indicative_value_unavailable")
    total = None if any(value is None for value in aggregate.values()) else sum(aggregate.values(), ZERO)
    rows = [dict(id=key, label=labels[key], kind=kinds[key], value=scalar(value),
                       weight=scalar(value / total) if total and value is not None else None)
            for key, value in sorted(aggregate.items(), key=lambda item: -abs(item[1] or ZERO))]
    classes = {}
    for key, amount in aggregate.items():
        name = kinds[key]
        previous = classes.get(name, ZERO)
        classes[name] = None if previous is None or amount is None else previous + amount
    by_class = [dict(id=kind, label=kind, kind=kind, value=scalar(value),
                           weight=scalar(value / total) if total and value is not None else None)
                for kind, value in sorted(classes.items(), key=lambda item: -abs(item[1] or ZERO))]
    return rows, by_class, scalar(live) if complete else None, timestamps, sorted(notes)
