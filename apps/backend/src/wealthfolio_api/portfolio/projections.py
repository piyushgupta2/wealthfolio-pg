from datetime import datetime, timedelta, timezone
from itertools import islice

from google.cloud.firestore_v1.base_query import FieldFilter

from ..jobs import Job
from ..ledger import LedgerError
from ..store import READ_OPTIONS, in_transaction

UTC = timezone.utc


class ProjectionStore:
    def __init__(self, ledger):
        self.ledger = ledger
        self.client = ledger.client
        self.workspace = ledger.workspace
        self.versions = self.workspace.collection("projections")
        self.job = Job(ledger, "rebuild")
        self.staged = 0

    def head(self):
        state = self.ledger._lookup(self.workspace) or {}
        return state.get("published_version"), state.get("input_revision", 0) != state.get("published_input_revision", 0)

    def begin(self, token, revision):
        self.versions.document(token).set({
            "state": "staging", "created_at": datetime.now(UTC), "source_revision": revision,
        })

    def stage(self, token, collection, documents):
        pending = iter(documents)
        target = self.versions.document(token).collection(collection)
        count = 0
        while chunk := list(islice(pending, 40)):
            if self.staged + len(chunk) > 10_000:
                raise LedgerError(413, "The rebuild exceeds its document write budget.")
            batch = self.client.batch()
            for key, data in chunk:
                batch.set(target.document(key), data)
            batch.commit(**READ_OPTIONS)
            count += len(chunk)
            self.staged += len(chunk)
        return count

    def publish(self, token, revision, info):
        ref = self.versions.document(token)

        def apply(tx):
            job = self.job.check(tx, token)
            workspace = self.ledger._lookup(self.workspace, tx) or {}
            if workspace.get("input_revision", 0) != revision:
                raise LedgerError(409, "Portfolio inputs changed during the rebuild. Run it again.")
            tx.set(ref, info | {"state": "complete", "source_revision": revision,
                                "published_at": datetime.now(UTC)})
            tx.set(self.workspace, {
                "published_version": token, "published_input_revision": revision,
                "previous_published_version": workspace.get("published_version"),
            }, merge=True)
            tx.update(self.job.ref, {"state": "complete", "updated_at": datetime.now(UTC),
                                     "completed": 1, "failed": 0, "token": job["token"]})

        return in_transaction(self.client, apply)

    def prune(self, limit=200):
        """Keep the active and previous builds and bound Firestore cleanup work."""
        cutoff = datetime.now(UTC) - timedelta(days=1)
        root = self.ledger._lookup(self.workspace) or {}
        keep = {root.get("published_version"), root.get("previous_published_version")}
        query = self.versions.where(filter=FieldFilter("created_at", "<", cutoff)).order_by("created_at")
        removed = 0
        for version in query.limit(5).get(**READ_OPTIONS):
            if version.id in keep or removed >= limit:
                continue
            for collection in ("valuationMonths", "balanceMonths", "benchmarkMonths", "displayFxMonths", "intradayDays", "holdings", "lots", "disposals", "accounts"):
                remaining = limit - removed
                if not remaining:
                    return removed
                children = version.reference.collection(collection).limit(remaining).get(**READ_OPTIONS)
                if children:
                    batch = self.client.batch()
                    for child in children:
                        batch.delete(child.reference)
                    batch.commit(**READ_OPTIONS)
                    removed += len(children)
            if removed < limit:
                version.reference.delete(**READ_OPTIONS)
                removed += 1
        return removed

    def version(self, token=None):
        root = self.ledger._lookup(self.workspace) or {}
        token = token or root.get("published_version")
        if token is None:
            return None, root, None
        if token not in {root.get("published_version"), root.get("previous_published_version")}:
            raise LedgerError(404, "This portfolio version is no longer available.")
        ref = self.versions.document(token)
        info = self.ledger._lookup(ref)
        if not info or info.get("state") != "complete":
            raise LedgerError(409, "This portfolio version is unavailable.")
        return ref, root, info
