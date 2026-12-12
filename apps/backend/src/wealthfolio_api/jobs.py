"""Firestore claims shared by manual and scheduled background invocations."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .ledger import LedgerError
from .store import READ_OPTIONS, in_transaction

UTC = timezone.utc


class Job:
    def __init__(self, store, name):
        self.store = store
        self.ref = store.workspace.collection("jobs").document(name)

    def status(self):
        state = self.ref.get(**READ_OPTIONS).to_dict() or {"state": "idle"}
        if state.get("state") in {"queued", "running"} and state["expires_at"] <= datetime.now(UTC):
            state["state"] = "expired"
        return {key: state[key] for key in ("state", "updated_at", "completed", "failed", "sources") if key in state}

    def reserve(self, *, queue=False, seconds=180):
        def apply(tx):
            state = self.ref.get(transaction=tx, **READ_OPTIONS).to_dict() or {}
            now = datetime.now(UTC)
            active = state.get("state") in {"queued", "running"} and state.get("expires_at", now) > now
            if active and (queue or state["state"] == "running"):
                return None
            token = uuid4().hex
            tx.set(self.ref, {
                "token": token, "state": "queued" if queue else "running",
                "manual": queue or (active and state["state"] == "queued"),
                "expires_at": now + timedelta(seconds=seconds), "updated_at": now,
                "completed": 0, "failed": 0, "sources": {},
            }, merge=True)
            return token

        return in_transaction(self.store.client, apply)

    def check(self, tx, token):
        state = self.ref.get(transaction=tx, **READ_OPTIONS).to_dict() or {}
        if (state.get("token") != token or state.get("state") != "running"
                or state["expires_at"] <= datetime.now(UTC)):
            raise LedgerError(409, "The job claim has expired.")
        return state

    def finish(self, token, *, completed=0, failed=0, sources=None, dispatch_failed=False):
        def apply(tx):
            state = self.ref.get(transaction=tx, **READ_OPTIONS).to_dict() or {}
            expected = "queued" if dispatch_failed else "running"
            now = datetime.now(UTC)
            if state.get("token") == token and state.get("state") == expected and state["expires_at"] > now:
                tx.update(self.ref, {
                    "state": "failed" if failed and not completed else "partial" if failed else "complete",
                    "completed": completed, "failed": failed, "sources": sources or {},
                    "updated_at": now,
                })

        in_transaction(self.store.client, apply)
