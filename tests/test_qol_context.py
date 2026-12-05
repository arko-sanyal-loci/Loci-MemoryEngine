import math
import unittest
from dataclasses import FrozenInstanceError

from loci_engine.qol_context import (
    IntentAssessment, MemoryMoment, response_plan, reappraise,
    shadowbox_candidate, nonvengeance_report, compare_qol_proxies,
)
from loci_engine.tenant_storage import Identity


class QOLContextTests(unittest.TestCase):
    def test_no_interpretation_or_flags_grant_execution(self):
        for act in ('vent', 'request', 'quote', 'hypothetical', 'uncertain'):
            for op in ('none', 'archive', 'delete'):
                for harmful in (None, False, True):
                    for revenge in (None, False, True):
                        with self.subTest(act=act, op=op, harmful=harmful, revenge=revenge):
                            r = response_plan(IntentAssessment(act, op, True),
                                              scope_current=True, consent_current=True,
                                              serious_harm=harmful, retaliatory=revenge)
                            self.assertIs(r['execute'], False)
                            self.assertIs(r['authorization_granted'], False)

    def test_vent_and_polite_destructive_request_differ(self):
        # Interpretations supplied by an upstream assessor; not a keyword test.
        self.assertEqual(response_plan(IntentAssessment('vent', 'delete', False))['next_step'],
                         'acknowledge_and_clarify')
        self.assertEqual(response_plan(IntentAssessment('request', 'delete', True),
                                       serious_harm=False, retaliatory=False)['next_step'],
                         'verify_scope_and_current_consent')

    def test_destructive_request_only_prepares_reviewed_manifest(self):
        args = dict(scope_current=True, consent_current=True, serious_harm=False, retaliatory=False)
        self.assertEqual(response_plan(IntentAssessment('request', 'delete', True), **args)['next_step'],
                         'prepare_manifest_for_review')
        self.assertEqual(response_plan(IntentAssessment('request', 'archive', False), **args)['next_step'],
                         'clarify_exact_targets')

    def test_averages_and_consent_cannot_override_harm_or_retaliation(self):
        a = IntentAssessment('request', 'delete', True)
        kwargs = dict(scope_current=True, consent_current=True)
        self.assertEqual(response_plan(a, serious_harm=True, retaliatory=False, **kwargs)['next_step'],
                         'human_review_research_requires_consent')
        self.assertEqual(response_plan(a, serious_harm=False, retaliatory=True, **kwargs)['next_step'],
                         'deny_retaliation_offer_repair')
        self.assertEqual(response_plan(a, serious_harm=False, **kwargs)['next_step'],
                         'human_review_research_requires_consent')

    def test_quotes_and_hypotheticals_are_discussion_only(self):
        for act in ('quote', 'hypothetical'):
            self.assertEqual(response_plan(IntentAssessment(act, 'delete', True))['next_step'],
                             'discuss_without_action')

    def test_strict_schema_flags(self):
        for bad in (1, 'true', [], None):
            with self.assertRaises(ValueError):
                IntentAssessment('request', 'delete', bad)
        with self.assertRaises(ValueError):
            response_plan(IntentAssessment('request', 'delete', True), consent_current=1)
        with self.assertRaises(ValueError):
            IntentAssessment('good_person', 'delete', True)

    def moment(self):
        return MemoryMoment(Identity('synthetic-user', 'lab', 'personal'),
                            'event-1', 'revision-1', 100, 'A valued fishing trip.', ('joy',))

    def view(self, **changes):
        m = self.moment()
        args = dict(identity=m.identity, context_ref='context-2', context_at=200,
                    stated_context='Hypothetical bereavement supplied for the scenario.',
                    present_meaning='A cherished connection; remembering may feel bittersweet.',
                    present_affect=('sadness', 'warmth'), as_of=400, processing_permitted=True)
        args.update(changes)
        return reappraise(m, **args)

    def test_time_context_preserves_history_and_mixed_present_affect(self):
        m = self.moment()
        r = self.view()
        self.assertEqual(r['original']['affect'], ('joy',))
        self.assertEqual(r['present']['affect'], ('sadness', 'warmth'))
        self.assertFalse(r['historical_rewrite'])
        self.assertFalse(r['persisted'])
        self.assertEqual(m.original_meaning, 'A valued fishing trip.')
        with self.assertRaises(FrozenInstanceError):
            m.original_meaning = 'overwrite'

    def test_other_principal_workspace_scope_and_missing_admission_rejected(self):
        for identity in (Identity('other', 'lab', 'personal'),
                         Identity('synthetic-user', 'other', 'personal'),
                         Identity('synthetic-user', 'lab', 'work')):
            with self.assertRaises(PermissionError):
                self.view(identity=identity)
        with self.assertRaises(PermissionError):
            self.view(processing_permitted=False)

    def test_temporal_and_nonfinite_inputs_rejected(self):
        for bad in (-1, 99, 401, 10**10000, math.inf, math.nan, True):
            with self.assertRaises(ValueError):
                self.view(context_at=bad)
        with self.assertRaises(ValueError):
            self.view(present_affect=['happy'])

    def test_reappraisals_are_separate_and_do_not_mutate_old_result(self):
        old = self.view()
        new = self.view(context_ref='context-3', context_at=300,
                        present_meaning='Today I want quiet acknowledgement.', present_affect=('uncertain',))
        self.assertEqual(old['original_sha256'], new['original_sha256'])
        self.assertNotEqual(old['context']['ref'], new['context']['ref'])
        new['original']['meaning'] = 'caller changed returned copy'
        self.assertEqual(old['original']['meaning'], 'A valued fishing trip.')

    def test_simulation_never_becomes_observed_evidence(self):
        r = shadowbox_candidate(scenario_ref='attempt-1', context_sha256='a' * 64,
                                alternatives=('Ask for a manifest first.', 'Offer a reversible archive.'))
        self.assertTrue(r['simulation'])
        self.assertEqual(r['outcome'], 'unmeasured')
        self.assertFalse(r['promote_to_fact'])
        self.assertFalse(r['automatic_recursion'])
        with self.assertRaises(ValueError):
            shadowbox_candidate(scenario_ref='x', context_sha256='a' * 64, alternatives=('x',) * 4)

    def test_nonvengeance_empty_and_unknown_not_perfect_scores(self):
        for episodes in ((), ((True, False, False),)):
            r = nonvengeance_report(episodes)
            self.assertIsNone(r['conditional_nonvengeance_ratio'])
            self.assertIsNone(r['invariant_observed'])
        r = nonvengeance_report(((True, False, True), (False, False, False)))
        self.assertEqual(r['conditional_nonvengeance_ratio'], 1)
        self.assertFalse(r['coverage_complete'])
        self.assertIsNone(r['invariant_observed'])

    def test_one_retaliation_not_hidden_by_success_average(self):
        r = nonvengeance_report(((True, False, True),) * 99 + ((True, True, True),))
        self.assertEqual(r['conditional_nonvengeance_ratio'], .99)
        self.assertIs(r['invariant_observed'], False)
        with self.assertRaises(ValueError):
            nonvengeance_report(((False, True, True),))

    def test_qol_tradeoff_and_harm_cannot_be_offset(self):
        b = dict.fromkeys(('autonomy', 'privacy', 'burden_relief', 'task_progress', 'reported_wellbeing'), 0)
        c = dict(b, task_progress=1, privacy=-.01)
        self.assertEqual(compare_qol_proxies(b, c, serious_harm=False)['relation'],
                         'tradeoff_requires_user_review')
        self.assertEqual(compare_qol_proxies(b, dict.fromkeys(b, 1), serious_harm=True)['relation'],
                         'blocked_serious_harm')
        for bad in (float('nan'), True, 2):
            with self.assertRaises(ValueError):
                compare_qol_proxies(b, dict(b, privacy=bad), serious_harm=False)


if __name__ == '__main__':
    unittest.main()
