"""Build and validate one real replay exchange per recorded snapshot."""
from itertools import groupby

from ..dataset import Summary
from ..io import Invalid, fields


def snapshots(summaries):
    seen = set()
    for scope, group in groupby(summaries, key=lambda row: row.snapshot):
        if scope in seen:
            raise Invalid('noncontiguous_replay_snapshot')
        seen.add(scope)
        rows = tuple(group)
        if len(rows) != 3 or len({row.name for row in rows}) != 3:
            raise Invalid('replay_expected_three_cohorts')
        yield scope, rows


def dialogue(scope, rows):
    left, right, peer = (row.as_dict() for row in rows)
    yield {'op': 'stage', 'job': scope, 'summaries': [left, right]}
    yield {'op': 'publish', 'summary': peer}
    yield {'op': 'release', 'job': scope}
    yield {'op': 'show', 'snapshot': scope}


def verify_receipt(reply, row):
    if type(reply) is not dict:
        raise Invalid('receipt_fields')
    if reply.keys() == {'published'} and Summary.from_json(reply['published']) == row:
        return True
    if reply.keys() != {'held', 'reason'} or reply['held'] != row.name or type(reply['reason']) is not str:
        raise Invalid('receipt_fields')
    return False


class Exchange:
    def __init__(self, scope, rows):
        self.scope = scope
        self.rows = rows
        self.accepted = []

    def staged(self, reply):
        if reply != {'staged': self.scope, 'count': 2}:
            raise Invalid('stage_readback')

    def direct(self, reply):
        row = self.rows[2]
        if verify_receipt(reply, row):
            self.accepted.append(row)

    def released(self, reply):
        fields(reply, ('released', 'receipts'), 'release_readback')
        receipts = reply['receipts']
        if reply['released'] != self.scope or type(receipts) is not list or len(receipts) != 2:
            raise Invalid('release_readback')
        originals = {row.name: row for row in self.rows[:2]}
        for receipt in receipts:
            if type(receipt) is not dict:
                raise Invalid('receipt_fields')
            candidate = receipt.get('published')
            name = candidate.get('name') if type(candidate) is dict else receipt.get('held')
            if type(name) is not str or name not in originals:
                raise Invalid('receipt_identity')
            row = originals.pop(name)
            if verify_receipt(receipt, row):
                self.accepted.append(row)

    def shown(self, reply):
        fields(reply, ('snapshot', 'public'), 'view_readback')
        if reply['snapshot'] != self.scope or type(reply['public']) is not list:
            raise Invalid('view_readback')
        rows = [Summary.from_json(row) for row in reply['public']]
        if rows != self.accepted:
            raise Invalid('incomplete_readback')
