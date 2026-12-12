from datetime import date
from decimal import localcontext

from .holdings import PRECISION, ZERO, number, scalar
from .ledger import LedgerError
from .models import ApiModel
from .portfolio.projections import ProjectionStore
from .portfolio.published import select_accounts


class Summary(ApiModel):
    as_of: date
    currency: str
    account_value: str | None
    standalone_value: str | None
    net_worth: str | None


def published_summary(store, version=None):
    ref, _, info = ProjectionStore(store).version(version)
    if ref is None:
        raise LedgerError(409, "Publish the portfolio before requesting a summary.")
    accounts = select_accounts(store, ref, None)
    values = [number(row["summary"]["net_worth"]) for row in accounts]
    # Matched asset and cash transfers remain in whole-portfolio value while in transit.
    scopes = {row["account_id"] for row in accounts}
    values.extend(number(value) for row in accounts for other, value in row["summary"].get("transit", {}).items()
                  if other in scopes)
    balance = number(info.get("balance_close", "0"))
    with localcontext() as context:
        context.prec = PRECISION
        total = sum(values, ZERO) if all(value is not None for value in values) else None
        net_worth = total + balance if total is not None and balance is not None else None
    return ref.id, Summary(as_of=info["as_of"], currency=info["base_currency"],
                           account_value=scalar(total), standalone_value=scalar(balance), net_worth=scalar(net_worth))
