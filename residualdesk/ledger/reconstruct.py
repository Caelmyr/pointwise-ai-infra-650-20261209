"""Read saved desk replies as a public-release history for auditing."""
from dataclasses import dataclass

from ..dataset import Summary
from ..io import Invalid, decode, lines
from .store import Ledger


@dataclass(slots=True)
class Readback:
    checked_views: int = 0
    issued_rows: int = 0
    held_rows: int = 0

    def as_dict(self):
        return {'checked_views': self.checked_views, 'issued_rows': self.issued_rows,
                'held_rows': self.held_rows}


class History:
    def __init__(self):
        self.ledger = Ledger()
        self.count = Readback()

    def receipt(self, value):
        if type(value) is not dict:
            raise Invalid('history_receipt')
        if value.keys() == {'published'}:
            summary = Summary.from_json(value['published'])
            self.ledger.snapshot(summary.snapshot).publish(summary)
            self.count.issued_rows += 1
        elif value.keys() == {'held', 'reason'} and all(type(x) is str for x in value.values()):
            self.count.held_rows += 1
        else:
            raise Invalid('history_receipt')

    def observe(self, row):
        if type(row) is not dict:
            raise Invalid('history_row')
        if 'public' in row:
            if 'snapshot' not in row or self.ledger.show(row['snapshot']) != row:
                raise Invalid('history_readback')
            self.count.checked_views += 1
        elif 'receipts' in row:
            if type(row['receipts']) is not list:
                raise Invalid('history_release')
            for receipt in row['receipts']:
                self.receipt(receipt)
        elif 'staged' not in row and 'error' not in row:
            self.receipt(row)


def verify_history(stream):
    history = History()
    for line in lines(stream):
        history.observe(decode(line))
    return history.count.as_dict()
