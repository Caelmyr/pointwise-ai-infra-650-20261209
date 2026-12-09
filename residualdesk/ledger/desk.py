"""Serve the publication command protocol over a single ordered ledger."""
from ..dataset import Summary
from ..io import Invalid, decode, fields, lines
from .privacy import exposed_samples
from .store import Ledger, Pending


EVENT_FIELDS = {'stage': ('job', 'summaries'), 'release': ('job',), 'publish': ('summary',), 'show': ('snapshot',)}


class Desk:
    def __init__(self):
        self.public = Ledger()
        self.pending = Pending()

    def check(self, snapshot, row):
        if row.name in snapshot:
            return 'duplicate_name'
        if len(row.cohort.members) < 3:
            return 'small_cohort'
        public_members = (issued.cohort.members for issued in snapshot)
        if exposed_samples(public_members, row.cohort.members):
            return 'sample_reconstruction'
        return None

    def publish_summary(self, row):
        snapshot = self.public.snapshot(row.snapshot)
        reason = self.check(snapshot, row)
        if reason:
            return {'held': row.name, 'reason': reason}
        snapshot.publish(row)
        return {'published': row.as_dict()}

    def release_order(self, rows):
        return rows

    def release(self, job):
        rows = self.pending.take(job)
        return {'released': job, 'receipts': [self.publish_summary(row) for row in self.release_order(rows)]}

    def dispatch(self, event):
        if type(event) is not dict or type(event.get('op')) is not str or event['op'] not in EVENT_FIELDS:
            raise Invalid('unknown_operation')
        op = event['op']
        fields(event, ('op', *EVENT_FIELDS[op]))
        if op == 'stage':
            job = event['job']
            return {'staged': job, 'count': self.pending.stage(job, event['summaries'])}
        if op == 'publish':
            return self.publish_summary(Summary.from_json(event['summary']))
        if op == 'release':
            return self.release(event['job'])
        return self.public.show(event['snapshot'])


def replies(desk, source):
    for line in lines(source):
        try:
            yield desk.dispatch(decode(line))
        except Invalid as error:
            yield {'error': str(error)}
