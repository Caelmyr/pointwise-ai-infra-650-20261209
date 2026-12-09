"""Detailed aggregate reconciliation for the team holding original residuals."""
from collections import Counter
from dataclasses import dataclass

from .model import Cohort, Summary
from ..io import Invalid, decode, lines


@dataclass(frozen=True, slots=True)
class Difference:
    name: str
    snapshot: str
    received: int
    recomputed: int

    def as_dict(self):
        return {'name': self.name, 'snapshot': self.snapshot, 'received': self.received,
                'recomputed': self.recomputed, 'delta': self.received - self.recomputed}


class Reconciliation:
    def __init__(self, corpus):
        self.corpus = corpus
        self.totals = Counter()
        self.differences = []
        self._seen = set()

    def observe(self, value):
        row = Summary.from_json(value)
        identity = row.snapshot, row.name
        if identity in self._seen:
            raise Invalid('duplicate_summary')
        reconstructed = self.corpus.summarize(row.cohort).total
        self._seen.add(identity)
        self.totals[row.snapshot] += 1
        if row.total != reconstructed:
            self.differences.append(Difference(row.name, row.snapshot, row.total, reconstructed))

    def report(self):
        return {'verified': sum(self.totals.values()), 'by_snapshot': dict(self.totals),
                'differences': [item.as_dict() for item in self.differences]}


def reconcile(corpus, summaries):
    report = Reconciliation(corpus)
    for raw in lines(summaries):
        report.observe(decode(raw))
    return report.report()


def membership(corpus, requests):
    for raw in lines(requests):
        cohort = Cohort.from_json(decode(raw))
        row = corpus.summarize(cohort)
        yield {'snapshot': row.snapshot, 'name': row.name, 'size': len(cohort.members), 'total': row.total}
