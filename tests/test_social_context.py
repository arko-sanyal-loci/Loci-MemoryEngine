"""Fictional stated schedules only: no private records, legal rules or country norms."""
from dataclasses import FrozenInstanceError,replace
from datetime import datetime,timezone
import json
import unittest
from zoneinfo import ZoneInfo

from loci_engine.social_context import (UTCInterval,TimeReport,MoneyReport,CommunicationPreference,
    InstitutionRelationship,StatedSocialContext,ScheduleProposal,assess_social_plan)
from loci_engine.tenant_storage import Identity


def instant(hour,minute=0,day=5):return datetime(2026,12,day,hour,minute,tzinfo=timezone.utc)
def window(start,end):return UTCInterval(instant(start),instant(end))


class SocialContextTests(unittest.TestCase):
    def setUp(self):
        self.identity=Identity('fictional_a','lab','work');self.period=UTCInterval(instant(0),instant(0,day=6))
        self.context=StatedSocialContext(self.identity,'stated_context','revision_1',self.period,'Asia/Dhaka')
        self.proposal=ScheduleProposal(self.identity,'proposal_1',self.period,(window(9,11),))

    def assess(self,context=None,proposal=None,**kwargs):return assess_social_plan(context or self.context,proposal or self.proposal,**kwargs)

    def test_overlap_outside_and_category_union_without_double_count(self):
        context=replace(self.context,preferred_windows=(window(8,10),),care_windows=(UTCInterval(instant(9,15),instant(10,15)),),commute_windows=(UTCInterval(instant(10),instant(10,30)),),offline_windows=())
        metrics=self.assess(context)['metrics']
        self.assertEqual(metrics['proposed_minutes'],120);self.assertEqual(metrics['inside_preferred_minutes'],60);self.assertEqual(metrics['outside_preferred_minutes'],60)
        self.assertEqual(metrics['care_overlap_minutes'],60);self.assertEqual(metrics['commute_overlap_minutes'],30)
        self.assertEqual(metrics['known_constraint_union_overlap_minutes'],75);self.assertTrue(metrics['constraint_coverage_complete'])

    def test_within_category_overlaps_union_and_boundary_adjacent(self):
        c=replace(self.context,preferred_windows=(window(8,10),UTCInterval(instant(9),instant(10,30))))
        m=self.assess(c)['metrics'];self.assertEqual(m['inside_preferred_minutes'],90);self.assertEqual(m['outside_preferred_minutes'],30)
        c=replace(self.context,preferred_windows=(window(7,9),))
        self.assertEqual(self.assess(c)['metrics']['inside_preferred_minutes'],0)

    def test_unknown_distinct_from_explicit_empty_and_zero(self):
        m=self.assess()['metrics'];self.assertIsNone(m['outside_preferred_minutes']);self.assertIsNone(m['care_overlap_minutes']);self.assertFalse(m['constraint_coverage_complete'])
        c=replace(self.context,preferred_windows=(),care_windows=(),commute_windows=(),offline_windows=(),observed_paid=TimeReport(0,self.period,'observed'),desired_paid=TimeReport(0,self.period,'desired'),unpaid_work=TimeReport(0,self.period,'unpaid'))
        m=self.assess(c)['metrics'];self.assertEqual(m['outside_preferred_minutes'],120);self.assertEqual(m['care_overlap_minutes'],0);self.assertTrue(m['constraint_coverage_complete']);self.assertEqual(m['observed_minus_desired_paid_minutes'],0);self.assertEqual(m['separately_stated_unpaid_minutes'],0)

    def test_paid_gap_and_unpaid_report_remain_separate(self):
        c=replace(self.context,observed_paid=TimeReport(180,self.period,'observed'),desired_paid=TimeReport(120,self.period,'desired'),unpaid_work=TimeReport(90,self.period,'unpaid'))
        m=self.assess(c)['metrics'];self.assertEqual(m['observed_minus_desired_paid_minutes'],60);self.assertEqual(m['separately_stated_unpaid_minutes'],90)
        c=replace(c,desired_paid=TimeReport(240,self.period,'desired'));self.assertEqual(self.assess(c)['metrics']['observed_minus_desired_paid_minutes'],-60)

    def test_report_period_mismatch_is_incomparable_not_fake_gap(self):
        other=UTCInterval(instant(0,day=6),instant(0,day=7))
        c=replace(self.context,observed_paid=TimeReport(60,self.period,'observed'),desired_paid=TimeReport(60,other,'desired'),unpaid_work=TimeReport(30,other,'unpaid'))
        r=self.assess(c);self.assertIsNone(r['metrics']['observed_minus_desired_paid_minutes']);self.assertIsNone(r['metrics']['separately_stated_unpaid_minutes']);self.assertIn('paid_work_periods_incomparable',r['missing_or_incomparable_reasons'])

    def test_currency_period_and_budget_unknown_no_exchange_or_wealth_inference(self):
        c=replace(self.context,available_budget=MoneyReport(100,'USD',self.period,'budget'))
        p=replace(self.proposal,cost=MoneyReport(150,'USD',self.period,'cost'))
        self.assertEqual(self.assess(c,p)['metrics']['budget_shortfall_minor_units'],50)
        p=replace(p,cost=MoneyReport(50,'USD',self.period,'cost'));self.assertEqual(self.assess(c,p)['metrics']['budget_shortfall_minor_units'],0)
        p=replace(p,cost=MoneyReport(150,'EUR',self.period,'cost'));self.assertIsNone(self.assess(c,p)['metrics']['budget_shortfall_minor_units'])
        p=replace(p,cost=None);self.assertIsNone(self.assess(c,p)['metrics']['budget_shortfall_minor_units'])
        c=replace(c,available_budget=MoneyReport(0,'USD',self.period,'budget'));p=replace(p,cost=MoneyReport(1,'USD',self.period,'cost'));self.assertEqual(self.assess(c,p)['metrics']['budget_shortfall_minor_units'],1)

    def test_money_period_mismatch_and_role_schema_are_not_inferred(self):
        other=UTCInterval(instant(0,day=6),instant(0,day=7))
        c=replace(self.context,available_budget=MoneyReport(100,'USD',self.period,'budget'))
        p=replace(self.proposal,cost=MoneyReport(50,'USD',other,'cost'))
        self.assertIsNone(self.assess(c,p)['metrics']['budget_shortfall_minor_units'])
        with self.assertRaises(ValueError):replace(self.context,reporting_context=('manager means access',))
        with self.assertRaises(ValueError):InstitutionRelationship('institution','a','grants_access','b','source','revision')

    def test_channel_stated_availability_unknown_is_not_inferred(self):
        p=replace(self.proposal,channel='video');self.assertIsNone(self.assess(proposal=p)['metrics']['stated_channel_available'])
        c=replace(self.context,available_channels=('async_text',));self.assertFalse(self.assess(c,p)['metrics']['stated_channel_available'])
        p=replace(p,channel='async_text');self.assertTrue(self.assess(c,p)['metrics']['stated_channel_available'])

    def test_attributed_hierarchy_preferences_do_not_change_metrics_or_permissions(self):
        preference=CommunicationPreference('Ask before unscheduled calls.','stated_preference','revision_2')
        relationship=InstitutionRelationship('fictional_institution','subject_1','reports_to','party_2','relationship_statement','revision_3')
        c=replace(self.context,communication_preferences=(preference,),reporting_context=(relationship,))
        first=self.assess(c);second=self.assess(replace(c,reporting_context=(replace(relationship,relationship='peer'),)))
        self.assertEqual(first['metrics'],second['metrics']);self.assertFalse(first['context_labels_are_authority']);self.assertFalse(first['authorization_granted'])
        self.assertEqual(first['reporting_context'][0]['source_ref'],'relationship_statement');self.assertEqual(first['communication_preferences'][0]['source_revision'],'revision_2')
        json.dumps(first,allow_nan=False)

    def test_harm_unassessed_false_and_true_never_grant_action(self):
        for harm,status in ((None,'unassessed'),(False,'no_serious_harm_reported_by_caller'),(True,'immediate_human_review_required')):
            r=self.assess(serious_harm=harm);self.assertEqual(r['harm_review_status'],status)
            for flag in ('authorization_granted','persisted','population_inference','validated_qol_measure','production_admission','legal_assessment_performed'):self.assertFalse(r[flag])
        with self.assertRaises(ValueError):self.assess(serious_harm=1)

    def test_scope_owner_workspace_mismatch_rejected(self):
        for identity in (Identity('foreign','lab','work'),Identity('fictional_a','other','work'),Identity('fictional_a','lab','personal')):
            with self.subTest(identity=identity),self.assertRaises(PermissionError):self.assess(proposal=replace(self.proposal,identity=identity))
        other=UTCInterval(instant(0,day=6),instant(0,day=7))
        with self.assertRaises(ValueError):self.assess(proposal=replace(self.proposal,period=other,slots=(UTCInterval(instant(9,day=6),instant(10,day=6)),)))

    def test_local_naive_dst_ambiguous_subminute_invalid_dates_rejected(self):
        for start,end in ((datetime(2026,12,5,9),datetime(2026,12,5,10)),(datetime(2026,11,1,1,tzinfo=ZoneInfo('America/New_York'),fold=0),datetime(2026,11,1,2,tzinfo=ZoneInfo('America/New_York'))),(instant(10),instant(9)),(instant(9),instant(9)),(instant(9).replace(second=1),instant(10))):
            with self.subTest(start=str(start)),self.assertRaises(ValueError):UTCInterval(start,end)
        for zone in ('No/Such_Zone','../../etc/passwd'):
            with self.assertRaises(ValueError):replace(self.context,display_timezone=zone)

    def test_duplicate_overlapping_proposals_and_bounds_rejected(self):
        for slots in ((window(9,10),window(9,10)),(window(9,11),window(10,12)),[window(9,10)]):
            with self.assertRaises(ValueError):replace(self.proposal,slots=slots)
        with self.assertRaises(ValueError):replace(self.context,care_windows=(window(9,10),window(9,10)))
        with self.assertRaises(ValueError):replace(self.context,care_windows=(self.period,)*129)
        outside=UTCInterval(instant(23),instant(1,day=6))
        with self.assertRaises(ValueError):replace(self.context,care_windows=(outside,))

    def test_money_time_strict_numeric_no_country_or_legal_tables(self):
        for value in (True,-1,float('nan'),float('inf'),'60',1.5,10**10000):
            with self.subTest(kind='time',value_type=type(value).__name__),self.assertRaises(ValueError):TimeReport(value,self.period,'source')
            with self.subTest(kind='money',value_type=type(value).__name__),self.assertRaises(ValueError):MoneyReport(value,'USD',self.period,'source')
        with self.assertRaises(ValueError):MoneyReport(10,'usd',self.period,'source')
        with self.assertRaises(TypeError):replace(self.context,country='guessed_country')
        with self.assertRaises(TypeError):assess_social_plan(self.context,self.proposal,legal_rules={'unknown':48})

    def test_empty_proposal_and_input_immutability(self):
        p=replace(self.proposal,slots=());self.assertEqual(self.assess(proposal=p)['metrics']['proposed_minutes'],0)
        self.assertEqual(self.context.source_revision,'revision_1');self.assess()
        with self.assertRaises(FrozenInstanceError):self.context.source_revision='rewrite'


if __name__=='__main__':unittest.main()
