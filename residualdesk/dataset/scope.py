"""Compare corpus provenance and cohort coverage across two evaluation snapshots."""
from ..io import Invalid, decode, fields, lines, token


def compare_cohorts(corpus, input_stream):
    for raw in lines(input_stream):
        row = fields(decode(raw), ('baseline', 'candidate', 'members'), 'comparison_fields')
        first = token(row['baseline'], 'snapshot_label')
        second = token(row['candidate'], 'snapshot_label')
        if type(row['members']) is not list:
            raise Invalid('comparison_members')
        chosen = [token(value, 'member_label') for value in row['members']]
        if len(set(chosen)) != len(chosen):
            raise Invalid('duplicate_sample')
        if first not in corpus.snapshots or second not in corpus.snapshots:
            raise Invalid('unknown_snapshot')
        old, new = corpus.snapshots[first], corpus.snapshots[second]
        both, only_first, only_second, absent = [], [], [], []
        old_total = new_total = 0
        for key in chosen:
            if key in old and key in new:
                both.append(key)
                old_total += old[key]
                new_total += new[key]
            elif key in old:
                only_first.append(key)
            elif key in new:
                only_second.append(key)
            else:
                absent.append(key)
        yield {'baseline': first, 'candidate': second, 'comparable': both, 'baseline_only': only_first,
               'candidate_only': only_second, 'absent': absent,
               'baseline_total': old_total, 'candidate_total': new_total, 'delta': new_total-old_total}


def coverage(corpus, labels):
    """Count source membership per snapshot without using residual values."""
    for raw in lines(labels):
        row = fields(decode(raw), ('snapshots',), 'coverage_fields')
        entries = row['snapshots']
        if type(entries) is not list or not entries:
            raise Invalid('coverage_labels')
        ordered = [token(entry, 'snapshot_label') for entry in entries]
        if len(set(ordered)) != len(ordered):
            raise Invalid('duplicate_snapshot')
        domains = []
        for label in ordered:
            if label not in corpus.snapshots:
                raise Invalid('unknown_snapshot')
            domains.append(set(corpus.snapshots[label]))
        intersection = set.intersection(*domains)
        union = set.union(*domains)
        yield {'overlap':len(intersection),'unique_samples':len(union),
               'counts':[{'snapshot':name,'samples':len(domain)} for name,domain in zip(ordered,domains,strict=True)]}
