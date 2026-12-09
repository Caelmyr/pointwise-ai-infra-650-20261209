"""Immutable exact metrics and their cohort source records."""
from dataclasses import dataclass
from types import MappingProxyType

from ..io import Invalid, decode, fields, integer, token


@dataclass(frozen=True, slots=True)
class Cohort:
    snapshot: str
    name: str
    members: tuple[str, ...]

    @classmethod
    def from_json(cls, value):
        row = fields(value, ('snapshot', 'name', 'members'), 'cohort_fields')
        snapshot = token(row['snapshot'], 'snapshot_label')
        name = token(row['name'], 'cohort_label')
        entries = row['members']
        if type(entries) is not list:
            raise Invalid('cohort_members')
        members = tuple(token(entry, 'member_label') for entry in entries)
        if len(set(members)) != len(members):
            raise Invalid('duplicate_sample')
        return cls(snapshot, name, members)

    def as_dict(self):
        return {'snapshot': self.snapshot, 'name': self.name, 'members': list(self.members)}


@dataclass(frozen=True, slots=True)
class Summary:
    cohort: Cohort
    total: int

    @classmethod
    def from_json(cls, value):
        row = fields(value, ('snapshot', 'name', 'members', 'total'), 'summary_fields')
        cohort = Cohort.from_json({key: row[key] for key in ('snapshot', 'name', 'members')})
        return cls(cohort, integer(row['total'], 'summary_total'))

    @property
    def name(self):
        return self.cohort.name

    @property
    def snapshot(self):
        return self.cohort.snapshot

    def as_dict(self):
        return {**self.cohort.as_dict(), 'total': self.total}


class Corpus:
    def __init__(self, snapshots):
        self.snapshots = MappingProxyType(snapshots)

    @classmethod
    def load(cls, path):
        with open(path, 'rb') as source:
            raw = decode(source.read())
        if type(raw) is not dict:
            raise Invalid('corpus_shape')
        snapshots = {}
        for key, row in raw.items():
            key = token(key, 'snapshot_label')
            if type(row) is not dict:
                raise Invalid('snapshot_shape')
            snapshots[key] = MappingProxyType({token(name, 'member_label'): integer(value, 'residual_value')
                                               for name, value in row.items()})
        return cls(snapshots)

    def summarize(self, cohort):
        if cohort.snapshot not in self.snapshots:
            raise Invalid('unknown_snapshot')
        residuals = self.snapshots[cohort.snapshot]
        try:
            total = sum(residuals[name] for name in cohort.members)
        except KeyError as error:
            raise Invalid('unknown_sample') from error
        return Summary(cohort, total)
