"""Deterministic daily ledger fold. Decimal quantities and cash never pass through float."""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from heapq import heappop, heappush
import json

ZERO = Decimal(0)
ONE = Decimal(1)
PRECISION = 80
OPEN = {"POSITION_OPEN", "BTO", "STO", "SELL_SHORT"}
CLOSE = {"POSITION_CLOSE", "BTC", "STC", "BUY_TO_COVER"}
IN_KIND = {"DRIP", "DIVIDEND_IN_KIND", "STAKING_REWARD"}


def number(value):
    return None if value is None else Decimal(value)


def scalar(value):
    if value is None:
        return None
    if not value:
        return "0"
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def metadata(record):
    raw = record.get("metadata") or (record.get("legacy") or {}).get("record", {}).get("metadata")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {}
        except ValueError:
            pass
    return {}


def multiplier(asset):
    explicit = asset.get("contract_multiplier") or metadata(asset).get("contract_multiplier")
    if explicit is not None:
        amount = number(explicit)
        if not amount.is_finite() or amount <= ZERO:
            raise ValueError("Invalid contract multiplier.")
        return amount
    return Decimal(100) if asset.get("kind") == "OPTION" else ONE


def final_cash(fields, asset):
    """Normalize new trades at the write boundary; legacy missing values stay missing."""
    if fields.get("amount") is not None or fields.get("effective_type") not in {"BUY", "SELL"}:
        return
    with localcontext() as context:
        context.prec = PRECISION
        qty = number(fields.get("quantity"))
        price = number(fields.get("unit_price"))
        if qty is None or price is None:
            return
        charges = (number(fields.get("fee")) or ZERO) + (number(fields.get("tax")) or ZERO)
        gross = qty * price * multiplier(asset)
        signed = gross + charges if fields["effective_type"] == "BUY" else gross - charges
        fields["amount"] = scalar(abs(signed))
        fields["cash_direction"] = -1 if fields["effective_type"] == "BUY" or signed < ZERO else 1
        fields["cash_derived"] = True


@dataclass
class Lot:
    activity_id: str
    day: date
    quantity: Decimal
    basis: Decimal | None
    currency: str

    def to_record(self):
        return {
            "activity_id": self.activity_id, "day": self.day.isoformat(),
            "quantity": scalar(self.quantity), "basis": scalar(self.basis), "currency": self.currency,
        }


@dataclass
class Flow:
    currency: str
    amount: Decimal | None = None
    other: str | None = None
    outgoing: bool = False
    asset_id: str | None = None
    units: Decimal | None = None
    link: str | None = None


@dataclass
class AccountState:
    record: dict
    cash: dict = field(default_factory=lambda: defaultdict(Decimal))
    lots: dict = field(default_factory=lambda: defaultdict(list))
    realized: dict = field(default_factory=lambda: defaultdict(Decimal))
    income: dict = field(default_factory=lambda: defaultdict(Decimal))
    contribution: dict = field(default_factory=lambda: defaultdict(Decimal))
    internal_contribution: dict = field(default_factory=lambda: defaultdict(Decimal))
    disposals: list = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)
    diagnostics: set = field(default_factory=set)
    observed: bool = False

    def identifiers(self):
        return self.record["id"], self.record["currency"]


def cut_lots(lots, count, method):
    """Remove unsigned units, retaining basis and acquisition date of each fragment."""
    taken = []
    available = sum((abs(lot.quantity) for lot in lots), ZERO)
    if not available or not count:
        return taken
    count = min(count, available)
    if method == "HIFO":
        order = sorted(lots, key=lambda lot: (
            lot.basis is None, -(lot.basis or ZERO) / abs(lot.quantity), lot.day, lot.activity_id,
        ))
    else:
        order = sorted(lots, key=lambda lot: (lot.day, lot.activity_id), reverse=method == "LIFO")
    left = count
    for index, lot in enumerate(order):
        if not left:
            break
        size = abs(lot.quantity)
        units = min(size, left)
        if method == "WAC" and index < len(order) - 1:
            units = min(size, left, count * size / available)
        fraction = units / size
        basis = lot.basis
        piece = None if basis is None else (basis if units == size else basis * fraction)
        signed = units if lot.quantity > ZERO else -units
        taken.append(replace(lot, quantity=signed, basis=piece))
        lot.quantity -= signed
        if basis is not None:
            lot.basis = basis - piece
        left -= units
    lots[:] = [lot for lot in lots if lot.quantity]
    return taken


class Replay:
    def __init__(self, accounts, assets):
        self.accounts = {row["id"]: AccountState(row) for row in accounts}
        self.assets = assets
        self.in_transit = {}
        self.transfer_accounts = {}

    def day(self, day, events, pairs):
        with localcontext() as context:
            context.prec = PRECISION
            context.rounding = ROUND_HALF_EVEN
            for event in self._ordered(events, pairs):
                state = self.accounts[event["account_id"]]
                if event["status"] != "POSTED":
                    continue
                if state.record.get("tracking_mode") == "HOLDINGS":
                    continue
                self._apply(day, event, state, pairs.get(event["id"]))

    def _ordered(self, events, pairs):
        rows = list(events)
        indexes = {row["id"]: index for index, row in enumerate(rows)}
        # A same-account pair can share both timestamps; its hash order has no economic meaning.
        for row in events:
            index = indexes[row["id"]]
            paired_out = indexes.get(pairs.get(row["id"]))
            if (paired_out is not None and paired_out > index
                    and (row["effective_type"] == "TRANSFER_IN" or row.get("subtype") == "CONVERSION_IN")
                    and rows[paired_out]["account_id"] == row["account_id"]):
                other_id = rows[paired_out]["id"]
                rows[index], rows[paired_out] = rows[paired_out], rows[index]
                indexes[row["id"]], indexes[other_id] = paired_out, index
        predecessors = [set() for _ in rows]
        successors = [set() for _ in rows]
        prior = {}
        for index, row in enumerate(rows):
            account = row["account_id"]
            if account in prior:
                predecessors[index].add(prior[account])
            prior[account] = index
            if row["effective_type"] == "TRANSFER_IN" or row.get("subtype") == "CONVERSION_IN":
                paired_out = indexes.get(pairs.get(row["id"]))
                if paired_out is not None:
                    predecessors[index].add(paired_out)
            for before in predecessors[index]:
                successors[before].add(index)
        ready = []
        for index, deps in enumerate(predecessors):
            if not deps:
                heappush(ready, index)
        while ready:
            index = heappop(ready)
            yield rows[index]
            for dependent in successors[index]:
                predecessors[dependent].remove(index)
                if not predecessors[dependent]:
                    heappush(ready, dependent)
        for index, deps in enumerate(predecessors):
            if deps:
                self.accounts[rows[index]["account_id"]].diagnostics.add("transfer_order_cycle")
                yield rows[index]

    def _cash(self, state, event, value):
        currency, value = self._cash_terms(state, event, value)
        if not currency:
            state.diagnostics.add("missing_currency")
            return
        state.cash[currency] += value

    def _cash_terms(self, state, event, value):
        currency = event["currency"]
        _, account_currency = state.identifiers()
        fx = number(event.get("fx_rate"))
        if fx is not None and fx > ZERO and currency and currency != account_currency and value is not None:
            return account_currency, value * fx
        return currency, value

    def _apply(self, day, event, state, partner):
        kind = event["effective_type"]
        subtype = str(event.get("subtype") or "").upper()
        asset_id = event.get("asset_id")
        asset = self.assets.get(asset_id, {})
        raw_external = event.get("external_transfer")
        if raw_external is None:
            flow = metadata(event).get("flow")
            raw_external = flow.get("is_external") if isinstance(flow, dict) else None
        currency = event["currency"]
        charge = abs(number(event.get("fee")) or ZERO) + abs(number(event.get("tax")) or ZERO)
        amount = number(event.get("amount"))
        amount = abs(amount) if amount is not None else None
        qty = abs(number(event.get("quantity")) or ZERO)
        price = number(event.get("unit_price"))
        if kind in {"BUY", "SELL"}:
            self._trade(day, event, state, asset, qty, price, amount, charge, subtype)
            return
        if kind == "SPLIT":
            ratio = amount if amount is not None else qty
            if ratio <= ZERO:
                state.diagnostics.add("invalid_split")
            else:
                for lot in state.lots[asset_id]:
                    if lot.day < day:
                        lot.quantity *= ratio
            return
        if kind.startswith("TRANSFER_") or subtype in {"CONVERSION_IN", "CONVERSION_OUT"}:
            self._transfer(day, event, state, partner, qty, price, charge, raw_external)
            return
        if kind == "ADJUSTMENT" and subtype == "OPTION_EXPIRY":
            lots = state.lots[asset_id]
            self._dispose(day, event, state, lots, qty or sum((abs(x.quantity) for x in lots), ZERO), ZERO)
            return
        if subtype in {"RETURN_OF_CAPITAL", "NOTIONAL_DISTRIBUTION"}:
            if amount is None:
                state.diagnostics.add("missing_final_cash")
                return
            if kind == "DIVIDEND":
                self._cash(state, event, amount)
            gross = amount + charge if kind == "DIVIDEND" else amount
            lots = [lot for lot in state.lots[asset_id]
                    if lot.basis is not None and lot.quantity > ZERO and lot.currency == currency]
            basis = sum((lot.basis for lot in lots), ZERO)
            if not lots or len(lots) != len(state.lots[asset_id]):
                state.diagnostics.add("unknown_adjustment_basis")
                return
            if subtype == "RETURN_OF_CAPITAL":
                self._spread(lots, -min(basis, gross), by_basis=True)
                state.realized[currency] += max(ZERO, gross - basis)
                if kind == "ADJUSTMENT":
                    state.income[currency] -= gross
            else:
                self._spread(lots, gross)
                state.income[currency] += gross
            return
        if kind == "ADJUSTMENT":
            state.diagnostics.add("unsupported_adjustment")
            return
        if kind not in {"DIVIDEND", "INTEREST", "DEPOSIT", "WITHDRAWAL", "FEE", "TAX", "CREDIT"}:
            state.diagnostics.add("unknown_activity")
            return
        external = kind in {"DEPOSIT", "WITHDRAWAL"} or kind == "CREDIT" and (
            raw_external if raw_external is not None else subtype == "BONUS"
        )
        if amount is None:
            state.diagnostics.add("missing_final_cash")
            if external:
                state.flows.append(Flow(currency))
            return
        card_interest = kind == "INTEREST" and state.record.get("account_type") == "CREDIT_CARD"
        negative = kind in {"WITHDRAWAL", "FEE", "TAX"} or card_interest
        signed = -amount if negative else amount
        self._cash(state, event, signed)
        if external:
            state.contribution[currency] += signed
            flow_currency, flow_value = self._cash_terms(state, event, signed)
            state.flows.append(Flow(flow_currency, flow_value))
        if kind in {"DIVIDEND", "INTEREST", "CREDIT"} and not card_interest and not (kind == "CREDIT" and external):
            state.income[currency] += amount + charge
        if subtype in IN_KIND and asset_id and qty and kind in {"DIVIDEND", "INTEREST"}:
            self._trade(day, event | {"effective_type": "BUY", "cash_direction": -1},
                        state, asset, qty, price, amount, ZERO, "")

    def _spread(self, lots, total, by_basis=False):
        weights = [lot.basis if by_basis else abs(lot.quantity) for lot in lots]
        denominator = sum(weights, ZERO)
        if not denominator:
            return
        remainder = total
        for index, (lot, weight) in enumerate(zip(lots, weights, strict=True)):
            change = remainder if index == len(lots) - 1 else total * weight / denominator
            lot.basis += change
            remainder -= change

    def _trade(self, day, event, state, asset, qty, price, amount, charge, subtype):
        buying = event["effective_type"] == "BUY"
        currency = event["currency"]
        direction = event.get("cash_direction")
        if direction is None:
            direction = -1 if buying else 1
            if not buying and price is not None and amount is not None:
                derived = qty * price * multiplier(asset) - charge
                if derived < ZERO and abs(abs(derived) - amount) <= Decimal("0.00000001"):
                    direction = -1
        if amount is None:
            state.diagnostics.add("missing_final_cash")
        else:
            self._cash(state, event, amount * direction)
        if not event.get("asset_id") or not qty:
            state.diagnostics.add("missing_trade_units")
            return
        lots = state.lots[event["asset_id"]]
        opposite = bool(lots) and (lots[0].quantity < ZERO) == buying
        close_units = min(qty, sum((abs(x.quantity) for x in lots), ZERO)) if opposite else ZERO
        if close_units:
            proceeds = amount * close_units / qty if amount is not None else None
            self._dispose(day, event, state, lots, close_units, proceeds, direction=direction)
        remaining = qty - close_units
        if not remaining:
            return
        is_option = asset.get("kind") == "OPTION"
        allow_short = is_option or asset.get("kind") == "EQUITY" and subtype in OPEN
        if not buying and not allow_short or subtype in CLOSE:
            state.diagnostics.add("trade_exceeds_open_position")
            return
        basis = None if amount is None else amount * remaining / qty
        if not buying and basis is not None:
            basis *= direction
        lots.append(Lot(event["id"], day, remaining if buying else -remaining, basis, currency))

    def _dispose(self, day, event, state, lots, qty, cash, direction=1):
        method = state.record.get("cost_basis_method") or "FIFO"
        if method not in {"FIFO", "WAC", "LIFO", "HIFO"}:
            state.diagnostics.add("unsupported_cost_basis_method")
            return []
        pieces = cut_lots(lots, qty, method)
        remaining = cash
        currency = event["currency"]
        for index, lot in enumerate(pieces):
            proceeds = None if cash is None else remaining if index == len(pieces) - 1 else cash * abs(lot.quantity) / qty
            if proceeds is not None:
                remaining -= proceeds
            if lot.currency != currency or lot.basis is None or proceeds is None:
                gain = None
                state.diagnostics.add("unknown_disposal_gain")
            else:
                gain = lot.basis - proceeds if lot.quantity < ZERO else proceeds * direction - lot.basis
                state.realized[currency] += gain
            state.disposals.append({
                "activity_id": event["id"], "asset_id": event.get("asset_id"),
                "day": day.isoformat(), "acquired": lot.day.isoformat(),
                "quantity": scalar(lot.quantity), "basis": scalar(lot.basis),
                "value": scalar(proceeds), "gain": scalar(gain), "currency": currency,
            })
        return pieces

    def _transfer(self, day, event, state, partner, qty, price, charge, external):
        subtype = str(event.get("subtype") or "").upper()
        inward = event["effective_type"] == "TRANSFER_IN" or subtype == "CONVERSION_IN"
        conversion = subtype in {"CONVERSION_IN", "CONVERSION_OUT"}
        currency = event["currency"]
        asset_id = event.get("asset_id")
        other = self.transfer_accounts.get(partner)
        link = repr(sorted((event["id"], partner))) if other else None
        if not asset_id:
            amount = number(event.get("amount"))
            if amount is None:
                state.diagnostics.add("missing_final_cash")
                state.flows.append(Flow(currency, other=other, outgoing=not inward, link=link))
                return
            signed = abs(amount) if inward else -abs(amount)
            self._cash(state, event, signed)
            if partner and event.get("fx_conversion"):
                return
            state.contribution[currency] += signed
            if other or external is True:
                flow_currency, flow_value = self._cash_terms(state, event, signed)
                state.flows.append(Flow(flow_currency, flow_value, other, not inward, link=link))
            else:
                state.flows.append(Flow(currency))
            if partner and external is not True:
                state.internal_contribution[currency] += signed
            elif external is not True:
                state.diagnostics.add("unpaired_transfer")
            return

        if charge and not conversion:
            self._cash(state, event, -charge)
        lots = state.lots[asset_id]
        if not inward:
            method = state.record.get("cost_basis_method") or "FIFO"
            if method not in {"FIFO", "WAC", "LIFO", "HIFO"}:
                state.diagnostics.add("unsupported_cost_basis_method")
                return
            pieces = cut_lots(lots, qty, method)
            if sum((abs(lot.quantity) for lot in pieces), ZERO) < qty:
                state.diagnostics.add("transfer_missing_source_units")
            if partner:
                self.in_transit[partner] = pieces
            if not conversion:
                self._transfer_basis(state, pieces, -ONE, bool(partner))
                if (other or external is True) and sum((abs(lot.quantity) for lot in pieces), ZERO) == qty:
                    units = -sum((lot.quantity for lot in pieces), ZERO)
                    state.flows.append(Flow(currency, other=other, outgoing=True, asset_id=asset_id, units=units, link=link))
                else:
                    state.flows.append(Flow(currency, other=other, outgoing=True, link=link))
            return

        incoming = self.in_transit.pop(event["id"], []) if partner else []
        units = sum((abs(piece.quantity) for piece in incoming), ZERO)
        if conversion and (not units or not qty):
            state.diagnostics.add("unmatched_conversion")
            return
        if conversion:
            rest = qty
            for index, piece in enumerate(incoming):
                scaled = rest if index == len(incoming) - 1 else abs(piece.quantity) * qty / units
                piece.quantity = scaled.copy_sign(piece.quantity)
                rest -= scaled
        elif units < qty:
            uncovered = qty - units
            basis = price * uncovered * multiplier(self.assets.get(asset_id, {})) if price is not None else None
            incoming.append(Lot(event["id"], day, uncovered, basis, currency))
            if partner or external is not True:
                state.diagnostics.add("transfer_missing_source_units")
        elif units > qty:
            state.diagnostics.add("transfer_quantity_mismatch")
            return

        if incoming and lots and incoming[0].quantity.is_signed() != lots[0].quantity.is_signed():
            paired_units = min(sum((abs(lot.quantity) for lot in lots), ZERO),
                               sum((abs(lot.quantity) for lot in incoming), ZERO))
            cut_lots(lots, paired_units, state.record.get("cost_basis_method") or "FIFO")
            cut_lots(incoming, paired_units, "FIFO")
            state.diagnostics.add("transfer_netted_opposite_position")
        if charge and all(piece.basis is not None and piece.currency == currency for piece in incoming):
            self._spread(incoming, charge)
        lots.extend(incoming)
        if not conversion:
            self._transfer_basis(state, incoming, ONE, bool(partner and units == qty))
            if (other and units == qty) or external is True:
                signed_units = -qty if incoming and incoming[0].quantity.is_signed() else qty
                state.flows.append(Flow(currency, other=other, asset_id=asset_id, units=signed_units, link=link))
            else:
                state.flows.append(Flow(currency, other=other, link=link))

    def _transfer_basis(self, state, pieces, sign, internal):
        for piece in pieces:
            if piece.basis is None:
                state.diagnostics.add("missing_transfer_basis")
                continue
            amount = piece.basis * sign
            state.contribution[piece.currency] += amount
            if internal:
                state.internal_contribution[piece.currency] += amount
