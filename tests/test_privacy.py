from unittest import TestCase

from residualdesk.ledger.privacy import exposed_samples


class TestPrivacyGuard(TestCase):
    def test_conflict_cohorts_isolate_shared_sample(self):
        # left + right - slice = 2 * e: the shared residual is reconstructable.
        slice_ = ('a', 'b', 'c', 'd')
        left = ('a', 'b', 'e')
        right = ('c', 'd', 'e')
        self.assertEqual(exposed_samples([slice_], left), set())
        self.assertEqual(exposed_samples([slice_], right), set())
        self.assertEqual(exposed_samples([slice_, left], right), {'e'})
        self.assertEqual(exposed_samples([slice_, right], left), {'e'})

    def test_wide_cohort_keeps_every_sample_hidden(self):
        wide = ('a', 'b', 'c', 'd', 'f', 'g')
        left = ('a', 'b', 'e')
        right = ('c', 'd', 'e')
        self.assertEqual(exposed_samples([wide], left), set())
        self.assertEqual(exposed_samples([wide, left], right), set())

    def test_single_sample_total_is_its_raw_residual(self):
        self.assertEqual(exposed_samples([], ('only',)), {'only'})
        self.assertEqual(exposed_samples([('a', 'b', 'c')], ('a',)), {'a'})

    def test_disjoint_and_nested_cohorts(self):
        self.assertEqual(exposed_samples([('a', 'b', 'c')], ('d', 'e', 'f')), set())
        self.assertEqual(exposed_samples([('a', 'b', 'c', 'd')], ('a', 'b')), set())

    def test_duplicate_membership_changes_nothing(self):
        cohort = ('a', 'b', 'c')
        self.assertEqual(exposed_samples([cohort], cohort), set())
        self.assertEqual(exposed_samples([cohort, cohort], cohort), set())

    def test_sums_with_coefficients_besides_two(self):
        # Span of (a,b,c), (a,b,d), (c,d) reduces to unit vectors for c and d.
        self.assertEqual(exposed_samples([('a', 'b', 'c'), ('a', 'b', 'd')], ('c', 'd')),
                         {'c', 'd'})
        # The same span built in a different order reaches the same verdict only
        # once it is complete: the first bridging row alone stays safe.
        self.assertEqual(exposed_samples([('c', 'd')], ('a', 'b', 'c')), set())
        self.assertEqual(exposed_samples([('c', 'd'), ('a', 'b', 'c')], ('a', 'b', 'd')),
                         {'c', 'd'})

    def test_decision_uses_membership_only(self):
        # No totals are accepted, so the same membership gives the same verdict.
        self.assertEqual(exposed_samples([('a', 'b', 'e')], ('c', 'd', 'e')), set())

    def test_inputs_are_not_mutated(self):
        public = [('a', 'b', 'c')]
        candidate = ['a', 'b', 'd']
        snapshot = tuple(public[0])
        exposed_samples(public, candidate)
        self.assertEqual(public[0], snapshot)
        self.assertEqual(candidate, ['a', 'b', 'd'])
