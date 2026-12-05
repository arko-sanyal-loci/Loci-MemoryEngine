"""Pure stated-context arithmetic; no QOL score, cultural inference, law or auth.

Before real private use, separate current TenantAccess/purpose admission is needed.
"""
from dataclasses import asdict,dataclass
from datetime import datetime,timedelta,timezone
import re
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from .tenant_storage import Identity

MAX_INTERVALS=128
MAX_PERIOD_MINUTES=366*24*60 # Engineering bound, not a work-time or legal norm.


def label(value,limit=256):
    try:valid=type(value) is str and 1<=len(value.encode())<=limit and not any(ord(c)<32 or ord(c)==127 for c in value)
    except UnicodeError:valid=False
    if not valid:raise ValueError('bounded explicit label required')
    return value


def integer(value,maximum):
    if type(value) is not int or not 0<=value<=maximum:raise ValueError('bounded nonnegative exact integer required')


@dataclass(frozen=True)
class UTCInterval:
    start:datetime
    end:datetime
    def __post_init__(self):
        for p in (self.start,self.end):
            if type(p) is not datetime or p.tzinfo is not timezone.utc or p.fold or p.second or p.microsecond:raise ValueError('explicit UTC minute-aligned instants required; resolve local ambiguity first')
        if self.end<=self.start or self.minutes>MAX_PERIOD_MINUTES:raise ValueError('positive bounded interval required')
    @property
    def minutes(self):return (self.end-self.start)//timedelta(minutes=1)


@dataclass(frozen=True)
class TimeReport:
    minutes:int
    period:UTCInterval
    source_ref:str
    def __post_init__(self):
        if type(self.period) is not UTCInterval:raise ValueError('explicit report period required')
        integer(self.minutes,self.period.minutes);label(self.source_ref)


@dataclass(frozen=True)
class MoneyReport:
    minor_units:int
    currency:str
    period:UTCInterval
    source_ref:str
    def __post_init__(self):
        integer(self.minor_units,10**18)
        if type(self.currency) is not str or re.fullmatch('[A-Z]{3}',self.currency) is None:raise ValueError('exact three-letter currency label required; no FX inference')
        if type(self.period) is not UTCInterval:raise ValueError('explicit monetary period required')
        label(self.source_ref)


def intervals(value,period,unknown=True):
    if value is None and unknown:return
    if type(value) is not tuple or len(value)>MAX_INTERVALS or any(type(i) is not UTCInterval for i in value):raise ValueError('bounded immutable intervals required')
    if len(set(value))!=len(value):raise ValueError('duplicate intervals')
    if any(i.start<period.start or i.end>period.end for i in value):raise ValueError('interval outside assessment period')


def descriptions(value):
    if type(value) is not tuple or len(value)>8:raise ValueError('bounded immutable stated descriptions required')
    for item in value:label(item)


@dataclass(frozen=True)
class CommunicationPreference:
    preference:str
    source_ref:str
    source_revision:str
    def __post_init__(self):
        label(self.preference);label(self.source_ref);label(self.source_revision)


@dataclass(frozen=True)
class InstitutionRelationship:
    institution_ref:str
    subject_ref:str
    relationship:str
    other_party_ref:str
    source_ref:str
    source_revision:str
    def __post_init__(self):
        for v in (self.institution_ref,self.subject_ref,self.other_party_ref,self.source_ref,self.source_revision):label(v)
        if type(self.relationship) is not str or self.relationship not in ('reports_to','peer','collaborates_with'):raise ValueError('explicit relationship context required, never an authority grant')


@dataclass(frozen=True)
class StatedSocialContext:
    identity:Identity
    source_ref:str
    source_revision:str
    period:UTCInterval
    display_timezone:str
    preferred_windows:tuple[UTCInterval,...]|None=None
    care_windows:tuple[UTCInterval,...]|None=None
    commute_windows:tuple[UTCInterval,...]|None=None
    offline_windows:tuple[UTCInterval,...]|None=None
    observed_paid:TimeReport|None=None
    desired_paid:TimeReport|None=None
    unpaid_work:TimeReport|None=None
    available_budget:MoneyReport|None=None
    available_channels:tuple[str,...]|None=None
    communication_preferences:tuple[CommunicationPreference,...]=()
    reporting_context:tuple[InstitutionRelationship,...]=()
    def __post_init__(self):
        if type(self.identity) is not Identity or type(self.period) is not UTCInterval:raise ValueError('explicit identity binding and period required')
        label(self.source_ref);label(self.source_revision);label(self.display_timezone,128)
        try:ZoneInfo(self.display_timezone)
        except (ZoneInfoNotFoundError,ValueError) as exc:raise ValueError('known IANA display timezone required') from exc
        for v in (self.preferred_windows,self.care_windows,self.commute_windows,self.offline_windows):intervals(v,self.period)
        for v in (self.observed_paid,self.desired_paid,self.unpaid_work):
            if v is not None and type(v) is not TimeReport:raise ValueError('typed time report or unknown required')
        if self.available_budget is not None and type(self.available_budget) is not MoneyReport:raise ValueError('typed budget or unknown required')
        if self.available_channels is not None:
            descriptions(self.available_channels)
            if len(set(self.available_channels))!=len(self.available_channels):raise ValueError('duplicate channel')
        for values,kind in ((self.communication_preferences,CommunicationPreference),(self.reporting_context,InstitutionRelationship)):
            if type(values) is not tuple or len(values)>8 or any(type(v) is not kind for v in values):raise ValueError('bounded explicit attributed communication/relationship context required')
            if len(set(values))!=len(values):raise ValueError('duplicate attributed context')


@dataclass(frozen=True)
class ScheduleProposal:
    identity:Identity
    source_ref:str
    period:UTCInterval
    slots:tuple[UTCInterval,...]
    channel:str|None=None
    cost:MoneyReport|None=None
    def __post_init__(self):
        if type(self.identity) is not Identity or type(self.period) is not UTCInterval:raise ValueError('exact identity binding and period required')
        label(self.source_ref);intervals(self.slots,self.period,False)
        ordered=sorted(self.slots,key=lambda i:i.start)
        if any(a.end>b.start for a,b in zip(ordered,ordered[1:])):raise ValueError('overlapping proposed appointments require resolution')
        if self.channel is not None:label(self.channel)
        if self.cost is not None and type(self.cost) is not MoneyReport:raise ValueError('typed cost or unknown required')


def union(windows):
    result=[]
    for i in sorted(windows,key=lambda i:(i.start,i.end)):
        if result and i.start<=result[-1][1]:result[-1]=(result[-1][0],max(result[-1][1],i.end))
        else:result.append((i.start,i.end))
    return result


def overlap(left,right):
    a,b=union(left),union(right);i=j=total=0
    while i<len(a) and j<len(b):
        start=max(a[i][0],b[j][0]);end=min(a[i][1],b[j][1])
        if end>start:total+=(end-start)//timedelta(minutes=1)
        if a[i][1]<=b[j][1]:i+=1
        else:j+=1
    return total


def assess_social_plan(context,proposal,*,serious_harm=None):
    """Vector of comparable statements only. Identity/source labels are NOT auth."""
    if type(context) is not StatedSocialContext or type(proposal) is not ScheduleProposal:raise TypeError('typed explicit context and proposal required')
    if context.identity!=proposal.identity:raise PermissionError('cross-identity/workspace/scope planning refused')
    if context.period!=proposal.period:raise ValueError('same assessment period required')
    if serious_harm is not None and type(serious_harm) is not bool:raise ValueError('strict tri-state harm required')
    reasons=[];metrics={};duration=sum(i.minutes for i in proposal.slots)
    if context.preferred_windows is None:preferred=outside=None;reasons.append('preferred_windows_unknown')
    else:preferred=overlap(proposal.slots,context.preferred_windows);outside=duration-preferred
    metrics.update(proposed_minutes=duration,inside_preferred_minutes=preferred,outside_preferred_minutes=outside)
    known=[];complete=True
    for category in ('care','commute','offline'):
        windows=getattr(context,category+'_windows')
        metrics[category+'_overlap_minutes']=None if windows is None else overlap(proposal.slots,windows)
        if windows is None:complete=False;reasons.append(category+'_windows_unknown')
        else:known.extend(windows)
    metrics.update(known_constraint_union_overlap_minutes=overlap(proposal.slots,tuple(known)),constraint_coverage_complete=complete)
    observed,desired=context.observed_paid,context.desired_paid
    if observed is None or desired is None:gap=None;reasons.append('paid_work_report_or_preference_unknown')
    elif observed.period!=desired.period or observed.period!=context.period:gap=None;reasons.append('paid_work_periods_incomparable')
    else:gap=observed.minutes-desired.minutes
    metrics['observed_minus_desired_paid_minutes']=gap
    if context.unpaid_work is None:unpaid=None;reasons.append('unpaid_work_unknown')
    elif context.unpaid_work.period!=context.period:unpaid=None;reasons.append('unpaid_work_period_incomparable')
    else:unpaid=context.unpaid_work.minutes
    metrics['separately_stated_unpaid_minutes']=unpaid
    budget,cost=context.available_budget,proposal.cost
    if budget is None or cost is None:shortfall=None;reasons.append('cost_or_available_budget_unknown')
    elif budget.currency!=cost.currency or budget.period!=cost.period or budget.period!=context.period:shortfall=None;reasons.append('money_currency_or_period_incomparable')
    else:shortfall=max(0,cost.minor_units-budget.minor_units)
    metrics['budget_shortfall_minor_units']=shortfall;metrics['budget_currency_label']=budget.currency if shortfall is not None else None
    if proposal.channel is None or context.available_channels is None:channel=None;reasons.append('channel_or_access_unknown')
    else:channel=proposal.channel in context.available_channels
    metrics['stated_channel_available']=channel
    return {'format':'loci.social-plan.v1','identity_key':context.identity.key,'source_ref':context.source_ref,'source_revision':context.source_revision,'source_status':'explicitly_supplied_unverified_attribution','display_timezone':context.display_timezone,'metrics':metrics,'missing_or_incomparable_reasons':tuple(reasons),'communication_preferences':tuple(asdict(v) for v in context.communication_preferences),'reporting_context':tuple(asdict(v) for v in context.reporting_context),'context_labels_are_authority':False,'harm_review_status':('immediate_human_review_required' if serious_harm is True else 'no_serious_harm_reported_by_caller' if serious_harm is False else 'unassessed'),'legal_assessment_performed':False,'authorization_granted':False,'persisted':False,'population_inference':False,'validated_qol_measure':False,'production_admission':False}
