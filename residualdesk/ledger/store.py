"""Keep immutable summaries by public snapshot and by deferred export."""
from ..dataset import Summary
from ..io import Invalid, token


def summaries(raw):
    if type(raw) is not list or not raw:
        raise Invalid('summaries')
    result = tuple(Summary.from_json(item) for item in raw)
    if len({(row.snapshot, row.name) for row in result}) != len(result):
        raise Invalid('duplicate_name')
    return result


class Pending:
    def __init__(self):
        self._jobs = {}

    def stage(self, job, rows):
        job = token(job, 'job_id')
        if job in self._jobs:
            raise Invalid('job_id')
        candidate = summaries(rows)
        self._jobs[job] = candidate
        return len(candidate)

    def take(self, job):
        job = token(job, 'job_id')
        if job not in self._jobs:
            raise Invalid('unknown_job')
        return self._jobs.pop(job)


class Snapshot:
    def __init__(self, label):
        self.label = label
        self._rows = {}

    def __contains__(self, name):
        return name in self._rows

    def __iter__(self):
        return iter(self._rows.values())

    def publish(self, summary):
        if summary.snapshot != self.label or summary.name in self._rows:
            raise Invalid('publication_identity')
        self._rows[summary.name] = summary

    def show(self):
        return {'snapshot': self.label, 'public': [row.as_dict() for row in self]}


class Ledger:
    def __init__(self):
        self._snapshots = {}

    def snapshot(self, label):
        label = token(label, 'snapshot_label')
        if label not in self._snapshots:
            self._snapshots[label] = Snapshot(label)
        return self._snapshots[label]

    def show(self, label):
        label = token(label, 'snapshot_label')
        if label not in self._snapshots:
            return {'snapshot': label, 'public': []}
        return self._snapshots[label].show()
