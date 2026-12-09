from io import BytesIO
import json
from unittest import TestCase

from residualdesk.dataset import Summary
from residualdesk.io import Invalid
from residualdesk.ledger import Desk, replies
from residualdesk.ledger.reconstruct import verify_history
from residualdesk.ledger.store import Ledger, Pending


def row(name='left', snapshot='s', members=None, total=5):
    return {'snapshot':snapshot, 'name':name, 'members':['a','b','c'] if members is None else members, 'total':total}


def wire(*events):
    return BytesIO(b''.join(json.dumps(event).encode() + b'\n' for event in events))


class TestLedger(TestCase):
    def setUp(self):
        self.desk = Desk()

    def call(self, op, **args):
        return self.desk.dispatch({'op':op, **args})

    def test_no_view_side_effect(self):
        self.assertEqual(self.call('show',snapshot='s'), {'snapshot':'s','public':[]})
        self.call('stage',job='one',summaries=[row()])
        self.assertEqual(self.call('show',snapshot='s')['public'], [])
        released = self.call('release',job='one')
        self.assertEqual(released, {'released':'one','receipts':[{'published':row()}]})
        self.assertEqual(self.call('show',snapshot='s')['public'], [row()])

    def test_committed_duplicate_keeps_total(self):
        # TRAP-26: a duplicate publication cannot replace an issued total.
        self.assertEqual(self.call('publish',summary=row()), {'published':row()})
        bad = row(total=1000)
        self.assertEqual(self.call('publish',summary=bad), {'held':'left','reason':'duplicate_name'})
        self.assertEqual(self.call('show',snapshot='s')['public'], [row()])

    def test_per_snapshot(self):
        # TRAP-49: reusing sample names cannot couple two snapshot versions.
        next = row(snapshot='new',total=-9)
        for entry in (row(),next):
            self.assertEqual(self.call('publish',summary=entry), {'published':entry})
        self.assertEqual(self.call('show',snapshot='s')['public'], [row()])
        self.assertEqual(self.call('show',snapshot='new')['public'], [next])

    def test_stage_validation_atomic(self):
        with self.assertRaisesRegex(Invalid, 'duplicate_name'):
            self.call('stage',job='one',summaries=[row(),row(total=4)])
        with self.assertRaisesRegex(Invalid, 'unknown_job'):
            self.call('release',job='one')
        self.assertEqual(self.call('stage',job='one',summaries=[row()]), {'staged':'one','count':1})

    def test_repeated_stage_leaves_prior_rows(self):
        self.call('stage',job='one',summaries=[row()])
        with self.assertRaisesRegex(Invalid, 'job_id'):
            self.call('stage',job='one',summaries=[row(total=8)])
        release = self.call('release',job='one')
        self.assertEqual(release['receipts'], [{'published':row()}])
        with self.assertRaisesRegex(Invalid, 'unknown_job'):
            self.call('release',job='one')

    def test_small_group_protects_snapshot(self):
        tiny = row(members=['a','b'])
        self.assertEqual(self.call('publish',summary=tiny), {'held':'left','reason':'small_cohort'})
        self.assertEqual(self.call('show',snapshot='s')['public'], [])
        self.assertEqual(self.call('publish',summary=row()), {'published':row()})

    def test_release_uses_actual_prior_publication(self):
        self.call('stage',job='one',summaries=[row(total=101),row('right')])
        self.call('publish',summary=row())
        issued = self.call('release',job='one')
        self.assertEqual(issued['receipts'], [{'held':'left','reason':'duplicate_name'}, {'published':row('right')}])
        self.assertEqual(self.call('show',snapshot='s')['public'], [row(),row('right')])

    def test_validation_keeps_session_open(self):
        commands = wire({'op':'publish','summary':row()}, {'op':'unexpected'}, {'op':'show','snapshot':'s'})
        result = list(replies(self.desk,commands))
        self.assertEqual(result, [{'published':row()},{'error':'unknown_operation'},{'snapshot':'s','public':[row()]}])

    def test_views_are_independent_instances(self):
        self.call('publish',summary=row())
        output = self.call('show',snapshot='s')
        output['public'][0]['members'].clear()
        self.assertEqual(self.call('show',snapshot='s')['public'], [row()])

    def test_store_refuses_cross_owner_write(self):
        born = Summary.from_json(row(snapshot='new'))
        own = Ledger().snapshot('s')
        with self.assertRaisesRegex(Invalid,'publication_identity'):
            own.publish(born)
        self.assertEqual(own.show(), {'snapshot':'s','public':[]})

    def test_pending_remove_once(self):
        pool = Pending()
        self.assertEqual(pool.stage('one',[row()]),1)
        [candidate] = pool.take('one')
        self.assertEqual(candidate,Summary.from_json(row()))
        with self.assertRaisesRegex(Invalid,'unknown_job'):
            pool.take('one')

    def test_audit_of_transcript(self):
        issued = {'published':row()}
        held = {'held':'left','reason':'duplicate_name'}
        result = {'snapshot':'s','public':[row()]}
        stream = wire(issued,{'released':'x','receipts':[held]},result,result)
        self.assertEqual(verify_history(stream), {'checked_views':2,'issued_rows':1,'held_rows':1})
        with self.assertRaisesRegex(Invalid,'history_readback'):
            verify_history(wire(issued,{'snapshot':'s','public':[row(total=20)]}))

    def test_scope_and_pending_duplicate_rules_are_independent(self):
        first = row('measurement','s',total=70)
        second = row('measurement','new',total=-70)
        self.call('stage', job='mixed', summaries=[first,second])
        self.assertEqual(self.call('show',snapshot='s')['public'],[])
        self.assertEqual(self.call('show',snapshot='new')['public'],[])
        self.call('publish',summary=second)
        issued = self.call('release',job='mixed')
        self.assertEqual(issued['receipts'],[{'published':first},{'held':'measurement','reason':'duplicate_name'}])
        self.assertEqual(self.call('show',snapshot='s')['public'],[first])
        self.assertEqual(self.call('show',snapshot='new')['public'],[second])

    def test_staged_mix_does_not_write_values_on_failed_validation(self):
        invalid = row('bad', members=['a','a','b'])
        bad_stage = {'op':'stage','job':'mixed','summaries':[row(),invalid]}
        good_stage = {'op':'stage','job':'mixed','summaries':[row()]}
        options = [bad_stage,good_stage,{'op':'release','job':'mixed'}, {'op':'show','snapshot':'s'}]
        self.assertEqual(list(replies(self.desk,wire(*options))),[{'error':'duplicate_sample'},
                         {'staged':'mixed','count':1},{'released':'mixed','receipts':[{'published':row()}]},
                         {'snapshot':'s','public':[row()]}])

    def test_reconstruction_hold_keeps_total_off_the_receipt(self):
        # TRAP-60: slice + left + right would recover sample e's raw residual.
        slice_ = row('slice', members=['a','b','c','d'], total=8)
        left = row('left', members=['a','b','e'], total=15)
        right = row('right', members=['c','d','e'], total=11)
        self.assertEqual(self.call('publish', summary=slice_), {'published': slice_})
        self.call('stage', job='export', summaries=[left, right])
        release = self.call('release', job='export')
        self.assertEqual(release['receipts'],
                         [{'published': left}, {'held': 'right', 'reason': 'sample_reconstruction'}])
        # The held receipt must not carry the unpublished total in any field.
        held = release['receipts'][1]
        self.assertEqual(set(held), {'held', 'reason'})
        view = self.call('show', snapshot='s')
        self.assertEqual(view['public'], [slice_, left])

    def test_wide_publication_allows_the_whole_staged_export(self):
        wide = row('wide', members=['a','b','c','d','f','g'], total=14)
        left = row('left', members=['a','b','e'], total=15)
        right = row('right', members=['c','d','e'], total=11)
        self.assertEqual(self.call('publish', summary=wide), {'published': wide})
        self.call('stage', job='export', summaries=[left, right])
        release = self.call('release', job='export')
        self.assertEqual(release['receipts'], [{'published': left}, {'published': right}])
        self.assertEqual(self.call('show', snapshot='s')['public'], [wide, left, right])

    def test_identical_staging_decides_against_actual_public_rows(self):
        # The same staged content is safe with one peer and unsafe with another.
        left = row('left', members=['a','b','e'], total=15)
        right = row('right', members=['c','d','e'], total=11)
        slice_ = row('slice', members=['a','b','c','d'], total=8)
        wide = row('wide', members=['a','b','c','d','f','g'], total=14)
        self.call('stage', job='export', summaries=[left, right])
        self.assertEqual(self.call('publish', summary=slice_), {'published': slice_})
        release = self.call('release', job='export')
        self.assertEqual(release['receipts'][1], {'held': 'right', 'reason': 'sample_reconstruction'})

        desk = Desk()
        desk.dispatch({'op':'stage','job':'export','summaries':[left, right]})
        self.assertEqual(desk.dispatch({'op':'publish','summary':wide}), {'published': wide})
        self.assertEqual([receipt.get('published') for receipt in desk.dispatch({'op':'release','job':'export'})['receipts']],
                         [left, right])

    def test_mutually_exclusive_candidates_release_one_safe_set(self):
        # Either staged row alone is safe with slice; releasing both is not.
        slice_ = row('slice', members=['a','b','c','d'], total=8)
        left = row('left', members=['a','b','e'], total=15)
        right = row('right', members=['c','d','e'], total=11)
        self.call('publish', summary=slice_)
        self.call('stage', job='export', summaries=[left, right])
        release = self.call('release', job='export')
        self.assertEqual(release['receipts'],
                         [{'published': left}, {'held': 'right', 'reason': 'sample_reconstruction'}])
        public_names = {item['name'] for item in self.call('show', snapshot='s')['public']}
        self.assertEqual(public_names, {'slice', 'left'})

    def test_direct_publish_is_guarded_too(self):
        tiny = row('second', members=['a','b'], total=4)
        unit = row('third', members=['c'], total=1)
        self.assertEqual(self.call('publish', summary=tiny),
                         {'held': 'second', 'reason': 'small_cohort'})
        self.assertEqual(self.call('publish', summary=unit),
                         {'held': 'third', 'reason': 'small_cohort'})
        # Direct publications are covered by the same reconstruction guard:
        # slice (abcd) plus abe is safe, but cde then solves for sample e.
        slice_ = row('slice', members=['a','b','c','d'], total=8)
        bridging = row('bridge', members=['a','b','e'], total=7)
        closing = row('closing', members=['c','d','e'], total=3)
        self.assertEqual(self.call('publish', summary=slice_), {'published': slice_})
        self.assertEqual(self.call('publish', summary=bridging), {'published': bridging})
        self.assertEqual(self.call('publish', summary=closing),
                         {'held': 'closing', 'reason': 'sample_reconstruction'})
        self.assertEqual(self.call('show', snapshot='s')['public'], [slice_, bridging])

    def test_reconstruction_guard_is_scoped_per_snapshot(self):
        left = row('left', snapshot='s', members=['a','b','e'], total=15)
        right = row('right', snapshot='s', members=['c','d','e'], total=11)
        slice_ = row('slice', snapshot='s', members=['a','b','c','d'], total=8)
        other = row('slice', snapshot='new', members=['a','b','c','d'], total=8)
        self.call('publish', summary=slice_)
        self.call('publish', summary=other)
        self.call('stage', job='export', summaries=[left, right])
        release = self.call('release', job='export')
        self.assertEqual(release['receipts'][1]['reason'], 'sample_reconstruction')
        # A fresh snapshot still accepts the same member geometry.
        self.assertEqual(self.call('publish', summary=row('left', snapshot='new',
                                                          members=['a','b','e'], total=15)),
                         {'published': row('left', snapshot='new', members=['a','b','e'], total=15)})
