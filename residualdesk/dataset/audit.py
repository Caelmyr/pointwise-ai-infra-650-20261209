"""Check produced or published aggregates against the archived corpus."""
from .model import Cohort, Summary
from ..io import Invalid, decode, fields, lines, token


def produce(corpus, requests):
    for line in lines(requests):
        yield corpus.summarize(Cohort.from_json(decode(line))).as_dict()


def audit_view(corpus, views):
    for line in lines(views):
        view = fields(decode(line), ('snapshot', 'public'), 'view_fields')
        snapshot = token(view['snapshot'], 'snapshot_label')
        if type(view['public']) is not list:
            raise Invalid('view_rows')
        wrong = []
        published_names = set()
        for raw in view['public']:
            row = Summary.from_json(raw)
            if row.snapshot != snapshot or row.name in published_names:
                raise Invalid('view_identity')
            published_names.add(row.name)
            expected = corpus.summarize(row.cohort).total
            if row.total != expected:
                wrong.append({'name': row.name, 'published': row.total, 'expected': expected})
        yield {'snapshot': snapshot, 'published_count': len(published_names), 'mismatches': wrong}
