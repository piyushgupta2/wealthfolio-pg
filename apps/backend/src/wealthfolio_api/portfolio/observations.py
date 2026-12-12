from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from ..ledger import LedgerError, digest, document_id
from ..ledger_models import Exact
from ..models import ApiModel, Currency
from ..store import READ_OPTIONS, in_transaction


class ObservedPosition(ApiModel):
    asset_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    quantity: Exact
    basis: Exact | None = None
    currency: Currency


class Observation(ApiModel):
    positions: Annotated[list[ObservedPosition], Field(max_length=200)]
    cash: Annotated[dict[Currency, Exact], Field(max_length=20)]
    contributions: Annotated[dict[Currency, Exact], Field(max_length=20)]

    @model_validator(mode="after")
    def validate_assets(self):
        if len({row.asset_id for row in self.positions}) != len(self.positions):
            raise ValueError("Include each instrument once.")
        if any(not document_id(row.asset_id) for row in self.positions):
            raise ValueError("An instrument ID is invalid.")
        return self


def write_observation(store, account_id, day, body, *, origin=None, dry_run=False, expected_version=None):
    day = day.isoformat()
    ref = store.workspace.collection("observedSnapshots").document(digest([account_id, day]))
    values = None if body is None else body.model_dump() | {"account_id": account_id, "day": day}

    def apply(tx):
        account = store.account(account_id, tx, writable=origin is None)
        if account.get("tracking_mode") != "HOLDINGS":
            raise LedgerError(422, "Set the account tracking mode to Holdings first.")
        snapshot = ref.get(transaction=tx, **READ_OPTIONS)
        current = snapshot.to_dict()
        version = snapshot.update_time.isoformat() if snapshot.exists else "new"
        if expected_version is not None and (expected_version != version or body is None and not snapshot.exists):
            raise LedgerError(409, "This snapshot changed. Reload it before saving or deleting.")
        if current is None and values is None or current and values and all(
            current.get(key) == value for key, value in values.items()
        ):
            return False
        if origin and current:
            raise LedgerError(409, "A different observation already exists on that date.")
        if body:
            assets = [store.assets.document(row.asset_id) for row in body.positions]
            if any(not item for item in store._many(assets, tx).values()):
                raise LedgerError(422, "Choose existing instruments for the snapshot.")
            if not dry_run:
                if origin:
                    values["legacy_source"] = origin
                tx.set(ref, (current or {}) | values)
        elif not dry_run:
            tx.delete(ref)
        if not dry_run:
            store._advance_revision(tx)
        return not dry_run

    return in_transaction(store.client, apply)
