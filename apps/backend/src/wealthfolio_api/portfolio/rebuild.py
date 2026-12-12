"""Replay workspace inputs and stage an authoritative portfolio snapshot."""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import localcontext
from itertools import groupby, islice

from ..balance_records import Balances
from ..holdings import ONE, PRECISION, Replay, ZERO, number, scalar
from ..ledger import LedgerError, digest
from ..market_data.store import MarketStore, months
from ..store import READ_OPTIONS
from .accounting import apply_observations, balance_statement, daily_delta, day_flows, value_account
from .inputs import MonthPrices, load_rebuild_inputs, pair_transfers
from .limits import MAX_FOLD_DAYS, PAGE
from .projections import ProjectionStore

UTC = timezone.utc


def benchmark_row(prices, asset, currency, day):
    price, _ = prices.get(f"price:{asset}", day)
    rate, _ = prices.fx(currency, day)
    return {"day": day.isoformat(), "value": scalar(price * rate) if rate and price else None}


def stage_benchmarks(projection, token, month, comparisons):
    return projection.stage(token, "benchmarkMonths", (
        (digest([benchmark, month]), {"benchmark": benchmark, "month": month, "rows": rows})
        for benchmark, rows in comparisons.items()
    ))


def rebuild(store, end, *, before_publish=None):
    projection = ProjectionStore(store)
    token = projection.job.reserve(seconds=1800)
    if not token:
        return {"state": "already_running"}
    try:
        revision, base, zone, accounts, assets, activity_rows, snapshot_rows = load_rebuild_inputs(store, end)
        event_groups = iter(groupby(activity_rows, key=lambda item: item[0]))
        observed_groups = iter(groupby(snapshot_rows, key=lambda item: item[0]))
        next_event = next(event_groups, None)
        next_observed = next(observed_groups, None)
        balances = Balances(store)
        # Carry the last known standalone value into the rebuild window.
        balance_start = max(balances.start(end), end - timedelta(days=MAX_FOLD_DAYS - 1))
        start = min(balance_start, (next_event or (end,))[0], (next_observed or (end,))[0])
        if (end - start).days >= MAX_FOLD_DAYS:
            raise LedgerError(413, "This portfolio exceeds the 10-year rebuild window.")
        views = store.workspace.collection("savedViews").limit(25).get(**READ_OPTIONS)
        benchmarks = {view.get("benchmark") for view in views} & assets.keys()
        replay = Replay(accounts.values(), assets)
        pairs, replay.transfer_accounts = pair_transfers(store, accounts, end, zone)
        market = MarketStore(store)
        projection.begin(token, revision)
        positions_by_account = {}
        carried_prices = {}
        disposal_pages = defaultdict(int)
        outstanding = defaultdict(dict)
        staged = 1
        with localcontext() as context:
            context.prec = PRECISION
            opening_month, opening_rows = None, {}
            if benchmarks and start > date.min:
                opening_day = start - timedelta(days=1)
                opening_month = opening_day.isoformat()[:7]
                opening_prices = MonthPrices(market, opening_day, opening_day, base, {})
                opening_rows = {
                    benchmark: [benchmark_row(opening_prices, benchmark, assets[benchmark].get("currency"), opening_day)]
                    for benchmark in benchmarks
                }
                if opening_month != start.isoformat()[:7]:
                    staged += stage_benchmarks(projection, token, opening_month, opening_rows)
            for month in months(start, end):
                first = max(start, date.fromisoformat(month + "-01"))
                end_of_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                last = min(end, end_of_month)
                prices = MonthPrices(market, first, last, base, carried_prices)
                values = defaultdict(list)
                comparisons = defaultdict(list, opening_rows if month == opening_month else {})
                standalones = {}
                display_rates = {}
                day = first
                while day <= last:
                    display_rates[day.isoformat()] = {}
                    for target in ("INR", "USD"):
                        if target == base:
                            display_rates[day.isoformat()][target] = "1"
                        else:
                            rate, _ = prices.fx(target, day)
                            display_rates[day.isoformat()][target] = scalar(ONE / rate) if rate else None
                    before = {key: (dict(state.income), dict(state.realized)) for key, state in replay.accounts.items()}
                    for state in replay.accounts.values():
                        state.flows.clear()
                    if next_event and next_event[0] == day:
                        events = [row for _, row in islice(next_event[1], 5001)]
                        if len(events) > 5000:
                            raise LedgerError(413, "A ledger day exceeds the replay input limit.")
                        replay.day(day, [row for row in events if row["account_id"] in accounts], pairs)
                        next_event = next(event_groups, None)
                    if next_observed and next_observed[0] == day:
                        snapshots = (row for _, row in next_observed[1] if row["account_id"] in accounts)
                        apply_observations(replay, snapshots)
                        next_observed = next(observed_groups, None)
                    flows_by_account = {key: day_flows(state, assets, prices, day)
                                        for key, state in replay.accounts.items()}
                    # Keep unsettled transfers part of both-account scopes until the receipt day.
                    for account_id, flows in flows_by_account.items():
                        for flow in flows:
                            other, link = flow["other"], flow["link"]
                            if other and other != account_id and link:
                                if flow["outgoing"]:
                                    value = number(flow["value"])
                                    outstanding[account_id][link] = (other, None if value is None else -value)
                    for account_id, flows in flows_by_account.items():
                        for flow in flows:
                            if flow["link"] and not flow["outgoing"]:
                                outstanding[flow["other"]].pop(flow["link"], None)
                    for account_id, state in replay.accounts.items():
                        row, holdings = value_account(state, assets, prices, day)
                        income, realized = before[account_id]
                        transit = {}
                        for other, amount in outstanding[account_id].values():
                            current = transit.get(other, ZERO)
                            transit[other] = None if amount is None or current is None else current + amount
                        row.update({
                            "flows": [{key: value for key, value in flow.items() if key != "link"}
                                      for flow in flows_by_account[account_id]],
                            "transit": {other: scalar(total) for other, total in transit.items()},
                            "daily_income": daily_delta(income, state.income, prices, day),
                            "daily_realized": daily_delta(realized, state.realized, prices, day),
                        })
                        values[account_id].append(row)
                        if day == end:
                            positions_by_account[account_id] = holdings
                    for benchmark in benchmarks:
                        comparisons[benchmark].append(benchmark_row(
                            prices, benchmark, assets[benchmark].get("currency"), day,
                        ))
                    if balances.rows:
                        standalones[day.isoformat()] = balances.value(day, prices)
                    day += timedelta(days=1)
                if standalones:
                    staged += projection.stage(token, "balanceMonths", [(month, {"values": standalones})])
                staged += projection.stage(token, "displayFxMonths", [(month, {"values": display_rates})])
                staged += stage_benchmarks(projection, token, month, comparisons)
                staged += projection.stage(token, "valuationMonths", (
                    (digest([account_id, month]), {"account_id": account_id, "month": month, "rows": rows})
                    for account_id, rows in values.items()
                ))
                for account_id, state in replay.accounts.items():
                    if sum(map(len, state.lots.values())) > 25_000:
                        raise LedgerError(413, "An account exceeds the open-lot budget.")
                    for offset in range(0, len(state.disposals), PAGE):
                        index = disposal_pages[account_id]
                        staged += projection.stage(token, "disposals", [(
                            digest([account_id, index]),
                            {"account_id": account_id, "index": index, "rows": state.disposals[offset:offset + PAGE]},
                        )])
                        disposal_pages[account_id] += 1
                    state.disposals.clear()
                if staged > 10_000:
                    raise LedgerError(413, "The rebuild exceeds its document write budget.")
            for account_id, state in replay.accounts.items():
                pages = (
                    (collection, records)
                    for collection, records in [
                        ("holdings", iter(positions_by_account[account_id])),
                        ("lots", (lot.to_record() | {"asset_id": asset_id}
                                  for asset_id, lots in state.lots.items() for lot in lots)),
                    ]
                )
                for collection, records in pages:
                    def chunks(records=records):
                        index = 0
                        while page := list(islice(records, PAGE)):
                            yield digest([account_id, index]), {"account_id": account_id, "index": index, "rows": page}
                            index += 1
                    staged += projection.stage(token, collection, chunks())
                    if staged > 10_000:
                        raise LedgerError(413, "The rebuild exceeds its document write budget.")
                cash = {currency: scalar(value) for currency, value in state.cash.items()}
                ending = values[account_id][-1]
                staged += projection.stage(token, "accounts", [(account_id, {
                    "account_id": account_id, "name": state.record["name"], "cash": cash,
                    "account_type": state.record["account_type"],
                    "archived": state.record["is_archived"], "summary": ending,
                    "cash_base": scalar(prices.sum_fx(state.cash, end, set())),
                })])
        if before_publish:
            before_publish()
        with localcontext() as context:
            context.prec = PRECISION
            statement = balance_statement(replay.accounts, positions_by_account, balances, prices, end,
                                          {key: values[key][-1] for key in replay.accounts})
        projection.publish(token, revision, {"base_currency": base, "as_of": end.isoformat(),
                                            "start": start.isoformat(), "replay_documents": staged,
                                            "balance_close": standalones.get(end.isoformat(), "0"),
                                            "has_balance_sheet": bool(balances.rows),
                                            "balance_statement": statement,
                                            "created_at": datetime.now(UTC)})
        return {"state": "complete", "version": token, "input_revision": revision}
    except Exception:
        projection.job.finish(token, failed=1)
        raise
