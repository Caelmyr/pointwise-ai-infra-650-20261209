from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from residualdesk.dataset import Cohort, Corpus, Summary, audit_view, produce
from residualdesk.dataset.report import membership, reconcile
from residualdesk.io import Invalid, decode


ROOT = Path(__file__).resolve().parents[1]


def wire(*rows):
    return BytesIO(b''.join(json.dumps(row).encode() + b'\n' for row in rows))


class TestDataset(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus.load(ROOT / 'cases/corpus.json')
        self.request = {'snapshot':'eval', 'name':'left', 'members':['a','b','e']}
        self.summary = {**self.request, 'total':15}

    def test_exact_total(self):
        row = Cohort.from_json(self.request)
        self.assertEqual(row.members, ('a','b','e'))
        self.assertEqual(self.corpus.summarize(row).as_dict(), self.summary)

    def test_signed_cancellation(self):
        # TRAP-32: preserve a small exact residual next to large cancelled contributions.
        corpus = Corpus({'s': {'large': 2**130, 'negative': -(2**130), 'delta': 7}})
        request = Cohort('s', 'c', ('large','delta','negative'))
        self.assertEqual(corpus.summarize(request).total, 7)
        self.assertEqual(corpus.summarize(Cohort('s', 'other', request.members[::-1])).total, 7)

    def test_duplicate_member_rejected(self):
        with self.assertRaisesRegex(Invalid, 'duplicate_sample'):
            Cohort.from_json({**self.request, 'members':['a','e','a']})

    def test_unknown_source(self):
        cases = (({'members':['ZZ']}, 'unknown_sample'), ({'snapshot':'zz'}, 'unknown_snapshot'))
        for replacement, reason in cases:
            with self.subTest(replacement=replacement), self.assertRaisesRegex(Invalid, reason):
                row = Cohort.from_json({**self.request, **replacement})
                self.corpus.summarize(row)

    def test_corpus_source_numeric_types(self):
        cases = ((True, 'residual_value'), (1.0, 'residual_value'), ([], 'snapshot_shape'))
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'corpus'
            for invalid, error in cases:
                new = invalid if isinstance(invalid,list) else {'a':invalid}
                path.write_text(json.dumps({'t':new}))
                with self.subTest(invalid=invalid), self.assertRaisesRegex(Invalid,error):
                    Corpus.load(path)

    def test_wire_types_and_duplicates(self):
        cases = ((b'{"a":1,"a":2}', 'duplicate_field'), (b'{"a":NaN}', 'invalid_json_number'),
                 (b'\xef', 'invalid_json'), (b'{"a"', 'invalid_json'))
        for line, reason in cases:
            with self.subTest(line=line), self.assertRaisesRegex(Invalid,reason):
                decode(line)

    def test_sparse_member_names(self):
        corpus = Corpus({'s': {'007': -8, '7': 17, '样本': 11}})
        first = Cohort('s','p',('007','样本'))
        second = Cohort('s','p',('7','样本'))
        self.assertEqual(corpus.summarize(first).total, 3)
        self.assertEqual(corpus.summarize(second).total, 28)

    def test_audit_mismatches_are_output(self):
        candidate = {**self.summary,'total':16}
        [audit] = audit_view(self.corpus, wire({'snapshot':'eval','public':[candidate]}))
        self.assertEqual(audit, {'snapshot':'eval','published_count':1,
                                 'mismatches':[{'name':'left','published':16,'expected':15}]})

    def test_audit_rejects_repeat_and_foreign(self):
        for rows in ([self.summary]*2, [{**self.summary,'snapshot':'other'}]):
            with self.subTest(rows=rows), self.assertRaisesRegex(Invalid,'view_identity'):
                list(audit_view(self.corpus, wire({'snapshot':'eval','public':rows})))

    def test_reconcile_precise_delta(self):
        row = {**self.summary,'total':-9}
        report = reconcile(self.corpus, wire(row))
        self.assertEqual(report['verified'], 1)
        self.assertEqual(report['by_snapshot'], {'eval':1})
        self.assertEqual(report['differences'], [{'snapshot':'eval','name':'left','received':-9,'recomputed':15,'delta':-24}])

    def test_reconcile_rejects_duplicate(self):
        with self.assertRaisesRegex(Invalid,'duplicate_summary'):
            reconcile(self.corpus, wire(self.summary,self.summary))

    def test_membership_and_producer_contracts(self):
        empty = {**self.request,'name':'empty','members':[]}
        self.assertEqual(list(produce(self.corpus,wire(self.request,empty))),
                         [self.summary,{**empty,'total':0}])
        self.assertEqual(list(membership(self.corpus,wire(self.request,empty))),
                         [{'snapshot':'eval','name':'left','size':3,'total':15},
                          {'snapshot':'eval','name':'empty','size':0,'total':0}])
        with self.assertRaisesRegex(Invalid, 'summary_total'):
            Summary.from_json({**self.summary,'total':False})

    def test_comparable_subset_and_exact_signed_change(self):
        from residualdesk.dataset.scope import compare_cohorts
        corpus = Corpus({'old':{'both':-2,'omitted':90}, 'new':{'both':4,'added':700}})
        request = {'baseline':'old','candidate':'new','members':['omitted','both','added','none']}
        [result] = compare_cohorts(corpus,wire(request))
        self.assertEqual(result['comparable'],['both'])
        self.assertEqual(result['baseline_only'],['omitted'])
        self.assertEqual(result['candidate_only'],['added'])
        self.assertEqual(result['absent'],['none'])
        self.assertEqual(result['baseline_total'],-2)
        self.assertEqual(result['candidate_total'],4)
        self.assertEqual(result['delta'],6)

    def test_coverage_rejects_unknown_and_repeated_scopes(self):
        from residualdesk.dataset.scope import coverage
        corpus = Corpus({'a':{'sample':2,'common':3},'b':{'common':4,'sample2':8},'c':{'common':10}})
        [result] = coverage(corpus,wire({'snapshots':['a','b','c']}))
        self.assertEqual(result,{'overlap':1,'unique_samples':3,
                                 'counts':[{'snapshot':'a','samples':2},{'snapshot':'b','samples':2},{'snapshot':'c','samples':1}]})
        malformed = (([], 'coverage_labels'), (['a','d'], 'unknown_snapshot'), (['b','b'], 'duplicate_snapshot'))
        for labels,error in malformed:
            with self.subTest(labels=labels), self.assertRaisesRegex(Invalid,error):
                list(coverage(corpus,wire({'snapshots':labels})))
