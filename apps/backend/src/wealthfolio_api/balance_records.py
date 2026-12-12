from bisect import bisect_right
from datetime import date

from .holdings import ZERO, number, scalar
from .store import READ_OPTIONS

MAX_ITEMS = 40


def records(store):
    return store.workspace.collection("balanceSheet")


class Balances:
    def __init__(self, store):
        self.rows = [(row["currency"], row["kind"] == "LOAN", [point["day"] for point in row["valuations"]],
                      [number(point["value"]) for point in row["valuations"]])
                     for doc in records(store).limit(MAX_ITEMS).get(**READ_OPTIONS) if (row := doc.to_dict())]

    def start(self, end):
        return min([end, *(date.fromisoformat(days[0]) for _, _, days, _ in self.rows)])

    def value(self, day, prices):
        amounts = {}
        for currency, debt, days, values in self.rows:
            index = bisect_right(days, day.isoformat()) - 1
            if index >= 0:
                amount = values[index]
                amounts[currency] = amounts.get(currency, ZERO) + (-amount if debt else amount)
        return scalar(prices.sum_fx(amounts, day, set()))
