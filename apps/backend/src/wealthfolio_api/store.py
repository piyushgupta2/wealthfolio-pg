from uuid import UUID

from google.api_core.exceptions import Aborted
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from .models import Account, AccountDetails, AccountPage, CreateAccount, SaveSettings, Settings

READ_OPTIONS = {"timeout": 5, "retry": None}
PAGE_SIZE = 50


class AccountMissing(Exception):
    pass


class AccountConflict(Exception):
    pass


def in_transaction(client, operation):
    # The SDK retries aborted transactions only, then wraps the final abort.
    try:
        return firestore.transactional(operation)(client.transaction(max_attempts=3))
    except ValueError as exc:
        if isinstance(exc.__cause__, Aborted):
            raise exc.__cause__ from None
        raise


def to_account(snapshot) -> Account:
    record = snapshot.to_dict()
    return Account(
        id=snapshot.id,
        name=record["name"],
        account_type=record["account_type"],
        currency=record["currency"],
        tracking_mode=record["tracking_mode"],
        is_archived=record["is_archived"],
    )


class WorkspaceStore:
    def __init__(self, client: firestore.Client):
        self.client = client
        self.workspace = client.collection("portfolios").document("main")
        self.accounts = self.workspace.collection("accounts")

    def account_page(self, archived: bool, after: UUID | None) -> AccountPage:
        query = (
            self.accounts.where(filter=FieldFilter("is_archived", "==", archived))
            .order_by("__name__")
            .limit(PAGE_SIZE + 1)
        )
        if after is not None:
            query = query.start_after({"__name__": self.accounts.document(str(after))})
        records = query.get(**READ_OPTIONS)
        next_cursor = f"{int(archived)}:{records[PAGE_SIZE - 1].id}" if len(records) > PAGE_SIZE else None
        return AccountPage(items=[to_account(record) for record in records[:PAGE_SIZE]], next_cursor=next_cursor)

    def get_account(self, account_id: UUID) -> Account:
        record = self.accounts.document(str(account_id)).get(**READ_OPTIONS)
        if not record.exists:
            raise AccountMissing()
        return to_account(record)

    def create_account(self, data: CreateAccount) -> tuple[Account, bool]:
        ref = self.accounts.document(str(data.id))
        fields = data.model_dump(exclude={"id"})

        def create(transaction):
            existing = ref.get(transaction=transaction, **READ_OPTIONS)
            if existing.exists:
                current = to_account(existing)
                if fields != current.model_dump(exclude={"id", "is_archived"}):
                    raise AccountConflict("An account with this ID already exists.")
                return current, False

            record = Account(**fields, id=data.id, is_archived=False)
            transaction.create(ref, record.model_dump(exclude={"id"}))
            self._advance_revision(transaction)
            return record, True

        return in_transaction(self.client, create)

    def edit_account(self, account_id: UUID, data: AccountDetails) -> Account:
        return self._change_account(account_id, data.model_dump())

    def archive_account(self, account_id: UUID, archived: bool) -> Account:
        return self._change_account(account_id, {"is_archived": archived})

    def _change_account(self, account_id: UUID, fields: dict) -> Account:
        ref = self.accounts.document(str(account_id))

        def change(transaction):
            existing = ref.get(transaction=transaction, **READ_OPTIONS)
            if not existing.exists:
                raise AccountMissing
            current = to_account(existing).model_dump()
            changes = {key: value for key, value in fields.items() if current[key] != value}
            if changes:
                transaction.update(ref, changes)
                if changes.keys() - {"name"}:
                    self._advance_revision(transaction)
            return Account(**(current | changes))

        return in_transaction(self.client, change)

    def delete_account(self, account_id: UUID) -> None:
        ref = self.accounts.document(str(account_id))

        def delete(transaction):
            if not ref.get(transaction=transaction, **READ_OPTIONS).exists:
                return
            # Future dependent-record writers must read the account in their transaction.
            for collection in ("activities", "observedSnapshots"):
                matches = (
                    self.workspace.collection(collection)
                    .where(filter=FieldFilter("account_id", "==", str(account_id)))
                    .limit(1)
                    .get(transaction=transaction, **READ_OPTIONS)
                )
                if matches:
                    raise AccountConflict("This account has financial records and can only be archived.")
            transaction.delete(ref)
            self._advance_revision(transaction)

        in_transaction(self.client, delete)

    def get_settings(self) -> Settings:
        fields = self.workspace.get(**READ_OPTIONS).to_dict() or {}
        return Settings(base_currency=fields.get("base_currency"), timezone=fields.get("timezone"))

    def save_settings(self, data: SaveSettings) -> Settings:
        fields = data.model_dump()

        def save(transaction):
            current = self.workspace.get(transaction=transaction, **READ_OPTIONS).to_dict() or {}
            if any(current.get(key) != value for key, value in fields.items()):
                transaction.set(
                    self.workspace, fields | {"input_revision": firestore.Increment(1)}, merge=True
                )
            return Settings(**fields)

        return in_transaction(self.client, save)

    def _advance_revision(self, transaction):
        transaction.set(self.workspace, {"input_revision": firestore.Increment(1)}, merge=True)
