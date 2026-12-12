"""Bounded quote-refresh samples for the currently published investment scope."""

from datetime import datetime, timedelta, timezone
from decimal import localcontext

from google.cloud.firestore_v1.base_query import FieldFilter

from .holdings import ONE, PRECISION, ZERO, number, scalar
from .market import MarketStore
from .portfolio import ProjectionStore
from .store import READ_OPTIONS, in_transaction

UTC = timezone.utc


def capture(store, job, token, now=None):
    # Import the existing versioned valuation functions without making the
    # dashboard route responsible for scheduling or writes.
    from .dashboard_routes import allocation_data, display_rates, live_rate, net_worth_totals, overview_inputs

    now = now or datetime.now(UTC)
    projection = ProjectionStore(store)
    ref, _, info = projection.version()
    if ref is None:
        return False
    if now <= info["published_at"]:
        return False
    accounts, holdings = overview_inputs(store, ref, ())
    accounts = [row for row in accounts if row.get("account_type") in {"SECURITIES", "CRYPTOCURRENCY"}]
    if not accounts:
        return False
    ids = {row["account_id"] for row in accounts}
    holdings = [row for row in holdings if row["account_id"] in ids]
    base, day = info["base_currency"], info["as_of"]
    points = MarketStore(store).latest()
    with localcontext() as context:
        context.prec = PRECISION
        _, _, value, timestamps, notes = allocation_data(accounts, holdings, base, points, day, info["published_at"])
        estimated, published, _ = net_worth_totals(accounts, value, ZERO)
        values = {}
        for target in {base, "INR", "USD"}:
            published_rate = display_rates(store, ref, datetime.fromisoformat(day).date(),
                                           datetime.fromisoformat(day).date(), base, target).get(day)
            latest_rate, _ = live_rate(points, target, base, day, info["published_at"])
            if target == base:
                latest_rate = ONE
            elif latest_rate is None:
                latest_rate = published_rate
            current = number(estimated) * latest_rate if estimated is not None and latest_rate is not None else None
            baseline = number(published) * published_rate if published is not None and published_rate is not None else None
            values[target] = scalar(current - baseline) if current is not None and baseline is not None else None
    sample = {
        "at": now,
        "gain": values,
        "latest_input_at": max(timestamps) if timestamps else None,
        "notes": notes,
    }
    day_key = now.date().isoformat()
    slot = str(now.hour * 12 + now.minute // 5)
    sample_ref = ref.collection("intradayDays").document(day_key)

    def apply(tx):
        job.check(tx, token)
        workspace = store._lookup(store.workspace, tx) or {}
        if workspace.get("published_version") != ref.id:
            return False
        document = store._lookup(sample_ref, tx) or {}
        samples = document.get("samples", {})
        previous = samples.get(slot)
        if previous and previous["at"] >= now:
            return False
        samples[slot] = sample
        tx.set(sample_ref, {"samples": samples})
        return True

    written = in_transaction(store.client, apply)
    if written:
        cutoff = (now.date() - timedelta(days=1)).isoformat()
        collection = ref.collection("intradayDays")
        old = collection.where(
            filter=FieldFilter("__name__", "<", collection.document(cutoff))
        ).limit(7).get(**READ_OPTIONS)
        if old:
            batch = store.client.batch()
            for document in old:
                batch.delete(document.reference)
            batch.commit(**READ_OPTIONS)
    return written


def recent(store, ref, published_at, now=None):
    now = now or datetime.now(UTC)
    start = max(published_at, now - timedelta(days=1))
    keys = {start.date().isoformat(), now.date().isoformat()}
    docs = store._many([ref.collection("intradayDays").document(key) for key in keys])
    return sorted(
        (sample for document in docs.values() if document
         for sample in document.get("samples", {}).values()
         if start <= sample["at"] <= now),
        key=lambda sample: sample["at"],
    )
