from bisect import bisect_right
from collections import defaultdict
from datetime import date

from ..holdings import Flow, Lot, ZERO, multiplier, number, scalar


def apply_observations(replay, snapshots):
    for row in snapshots:
        state = replay.accounts[row["account_id"]]
        state.cash.clear()
        state.lots.clear()
        before = dict(state.contribution)
        state.contribution.clear()
        state.internal_contribution.clear()
        state.cash.update({currency: number(value) for currency, value in row["cash"].items()})
        state.contribution.update({currency: number(value) for currency, value in row.get("contributions", {}).items()})
        for currency in before.keys() | state.contribution.keys():
            change = state.contribution.get(currency, ZERO) - before.get(currency, ZERO)
            if change:
                state.flows.append(Flow(currency, change))
        for position in row["positions"]:
            quantity = number(position["quantity"])
            if quantity:
                state.lots[position["asset_id"]].append(Lot(
                    row["id"], date.fromisoformat(row["day"]), quantity,
                    number(position.get("basis")), position["currency"],
                ))
        state.observed = True


def value_account(state, assets, prices, day):
    quality = set(state.diagnostics)
    if state.record.get("tracking_mode") == "HOLDINGS" and not state.observed:
        quality.add("missing_observation")
    amounts = defaultdict(type(ZERO), state.cash)
    positions = []
    complete = "missing_observation" not in quality
    for asset_id, lots in state.lots.items():
        if not lots:
            continue
        asset = assets.get(asset_id, {})
        quantity = sum((lot.quantity for lot in lots), ZERO)
        value = None
        point = None if asset.get("alternative") else prices.point(f"price:{asset_id}", day)
        price = number(point["value"]) if point else None
        carried = bool(point and point["day"] != day.isoformat())
        if not asset.get("alternative"):
            if price is None or not asset.get("currency"):
                quality.add("missing_price")
                complete = False
            else:
                if carried:
                    quality.add("carried_price")
                value = quantity * price * multiplier(asset)
                amounts[asset["currency"]] += value
        rate, _ = prices.fx(asset.get("currency"), day) if value is not None else (None, False)
        positions.append({
            "asset_id": asset_id, "symbol": asset.get("symbol", asset_id), "quantity": scalar(quantity),
            "name": asset.get("name") or (asset.get("legacy") or {}).get("record", {}).get("name"),
            "venue": asset.get("venue"), "unit_price": scalar(price),
            "price_day": point["day"] if point else None,
            "currency": asset.get("currency"), "market_value": scalar(value),
            "base_value": scalar(value * rate) if rate is not None else None,
            "kind": asset.get("kind", "Other"), "multiplier": scalar(multiplier(asset)),
            "excluded": bool(asset.get("alternative")),
            "basis": scalar(sum((lot.basis for lot in lots), ZERO))
            if all(lot.basis is not None and lot.currency == lots[0].currency for lot in lots) else None,
            "basis_currency": lots[0].currency if all(lot.currency == lots[0].currency for lot in lots) else None,
        })
    total = prices.sum_fx(amounts, day, quality) if complete else None
    contributions = prices.sum_fx(state.contribution, day, quality)
    return {
        "day": day.isoformat(), "net_worth": scalar(total), "contribution": scalar(contributions),
        "internal_contribution": scalar(prices.sum_fx(state.internal_contribution, day, quality)),
        "income": scalar(prices.sum_fx(state.income, day, quality)), "realized": scalar(prices.sum_fx(state.realized, day, quality)),
        "status": sorted(quality),
    }, positions


def day_flows(state, assets, prices, day):
    rows = []
    for flow in state.flows:
        currency = flow.currency
        amount = flow.amount
        if flow.units is not None:
            asset = assets.get(flow.asset_id, {})
            price, _ = prices.get(f"price:{flow.asset_id}", day)
            amount = flow.units * price * multiplier(asset) if price is not None else None
            currency = asset.get("currency")
        if amount is not None:
            rate, _ = prices.fx(currency, day)
            amount = amount * rate if rate is not None else None
        rows.append({"value": scalar(amount), "other": flow.other, "outgoing": flow.outgoing, "link": flow.link})
    return rows


def daily_delta(before, after, prices, day):
    delta = {code: after.get(code, ZERO) - before.get(code, ZERO)
             for code in before.keys() | after.keys()}
    return scalar(prices.sum_fx(delta, day, set()))


def balance_statement(states, positions, balances, prices, day, summaries):
    """Freeze the components needed to reconcile the published total.

    Storing these totals with the version prevents later manual edits or FX
    updates from being mixed into an older statement. A missing input makes the
    whole breakdown unavailable rather than silently understating either side.
    """
    active = {key for key, state in states.items() if not state.record.get("is_archived")}
    assets, liabilities = defaultdict(type(ZERO)), defaultdict(type(ZERO))
    expected = ZERO

    def record(category, value):
        if value is None:
            return False
        if value >= ZERO:
            assets[category] += value
        else:
            liabilities[category] -= value
        return True

    for key in active:
        state = states[key]
        summary = summaries[key]
        total = number(summary.get("net_worth"))
        if total is None:
            return None
        expected += total
        for currency, amount in state.cash.items():
            if not amount:
                continue
            rate, _ = prices.fx(currency, day)
            if not record("Cash", amount * rate if rate is not None else None):
                return None
        for row in positions[key]:
            if not row.get("excluded") and not record("Investments", number(row.get("base_value"))):
                return None
        for other, value in summary.get("transit", {}).items():
            if other in active:
                amount = number(value)
                if not record("Transfers in transit", amount):
                    return None
                expected += amount
    for currency, debt, days, values in balances.rows:
        index = bisect_right(days, day.isoformat()) - 1
        if index >= 0:
            rate, _ = prices.fx(currency, day)
            amount = values[index] * rate if rate is not None else None
            if not record("Manual liabilities" if debt else "Manual assets", -amount if debt and amount is not None else amount):
                return None
    standalone = number(balances.value(day, prices)) if balances.rows else ZERO
    if standalone is None:
        return None
    expected += standalone
    difference = expected - (sum(assets.values(), ZERO) - sum(liabilities.values(), ZERO))
    if difference:
        record("Conversion rounding", difference)
    return {"assets": {key: scalar(value) for key, value in assets.items()},
            "liabilities": {key: scalar(value) for key, value in liabilities.items()},
            "asset_total": scalar(sum(assets.values(), ZERO)),
            "liability_total": scalar(sum(liabilities.values(), ZERO)), "net_worth": scalar(expected)}
