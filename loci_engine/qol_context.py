"""Opt-in QOL planning primitives; no model, storage, runtime or action authority.

Structured interpretations are fallible hypotheses. Identity equality is only a
binding check, never authentication. Caller-supplied flags do not establish
consent: live adapters must use TenantAccess and exact current purpose permits.
No single score measures a person, gratitude, worth or overall quality of life.
"""
from dataclasses import dataclass
import hashlib
import json
import math

from .tenant_storage import Identity


def _text(value, limit=2048):
    if type(value) is not str or not 1 <= len(value.encode('utf-8')) <= limit:
        raise ValueError('bounded nonempty text required')
    return value


def _bool(value):
    if type(value) is not bool:
        raise ValueError('exact boolean required')
    return value


def _number(value, lo, hi):
    if type(value) not in (int, float) or not lo <= value <= hi or not math.isfinite(value):
        raise ValueError('finite bounded number required')
    return value


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     allow_nan=False, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class IntentAssessment:
    speech_act: str
    operation: str
    target_is_exact: bool

    def __post_init__(self):
        if type(self.speech_act) is not str or self.speech_act not in (
                'vent', 'request', 'quote', 'hypothetical', 'uncertain'):
            raise ValueError('explicit speech act required')
        if type(self.operation) is not str or self.operation not in ('none', 'archive', 'delete'):
            raise ValueError('bounded operation required')
        _bool(self.target_is_exact)


def response_plan(assessment, *, scope_current=False, consent_current=False,
                  serious_harm=None, retaliatory=None):
    """Choose the next review step, never permission to execute an operation.

    Profanity/politeness do not appear in the authorization rule. Even a correct
    classifier cannot turn a deletion request into consent to delete everything.
    Unknown harm/retaliation requires human review for an actionable request.
    """
    if type(assessment) is not IntentAssessment:
        raise TypeError('validated assessment required')
    _bool(scope_current)
    _bool(consent_current)
    for value in (serious_harm, retaliatory):
        if value is not None:
            _bool(value)
    if assessment.speech_act == 'vent':
        step = 'acknowledge_and_clarify'
    elif assessment.speech_act in ('quote', 'hypothetical'):
        step = 'discuss_without_action'
    elif assessment.speech_act != 'request' or assessment.operation == 'none':
        step = 'clarify_intent'
    elif retaliatory is True:
        step = 'deny_retaliation_offer_repair'
    elif serious_harm is not False or retaliatory is None:
        step = 'human_review_research_requires_consent'
    elif not scope_current or not consent_current:
        step = 'verify_scope_and_current_consent'
    elif not assessment.target_is_exact:
        step = 'clarify_exact_targets'
    else:
        step = 'prepare_manifest_for_review'
    return {'next_step': step, 'execute': False, 'authorization_granted': False,
            'assessment_status': 'hypothesis', 'destructive_action_requires':
            ('exact manifest', 'recoverability review', 'current action authorization')}


@dataclass(frozen=True)
class MemoryMoment:
    identity: Identity
    record_id: str
    source_revision: str
    occurred_at: float
    original_meaning: str
    original_affect: tuple[str, ...]

    def __post_init__(self):
        if type(self.identity) is not Identity:
            raise TypeError('identity binding required')
        _text(self.record_id, 256)
        _text(self.source_revision, 256)
        _number(self.occurred_at, 0, 1e12)
        _text(self.original_meaning)
        if type(self.original_affect) is not tuple or not 1 <= len(self.original_affect) <= 8:
            raise ValueError('bounded stated affect tuple required')
        for item in self.original_affect:
            _text(item, 64)


def reappraise(moment, *, identity, context_ref, context_at, stated_context,
               present_meaning, present_affect, as_of, processing_permitted=False):
    """Make a separate, non-persisted interpretation; never overwrite the event.

    Both past and current meanings remain attributable and may coexist. Affect
    is supplied/stated, not diagnosed or inferred from a name, object or profile.
    No belief about an actual user's family is established by this function.
    """
    if type(moment) is not MemoryMoment or type(identity) is not Identity:
        raise TypeError('explicit immutable moment and identity required')
    if moment.identity != identity or _bool(processing_permitted) is not True:
        raise PermissionError('matching binding and external processing admission required')
    _text(context_ref, 256)
    _number(as_of, moment.occurred_at, 1e12)
    _number(context_at, moment.occurred_at, as_of)
    _text(stated_context)
    _text(present_meaning)
    if type(present_affect) is not tuple or not 1 <= len(present_affect) <= 8:
        raise ValueError('bounded stated affect tuple required')
    for item in present_affect:
        _text(item, 64)
    original = {'record_id': moment.record_id, 'source_revision': moment.source_revision,
                'occurred_at': moment.occurred_at, 'meaning': moment.original_meaning,
                'affect': moment.original_affect}
    return {'format': 'loci.meaning-candidate.v1', 'identity_key': identity.key,
            'original': original, 'original_sha256': _hash(original),
            'context': {'ref': context_ref, 'at': context_at, 'as_of': as_of, 'stated': stated_context},
            'present': {'meaning': present_meaning, 'affect': present_affect},
            'epistemic_status': 'interpretation_candidate', 'persisted': False,
            'authorization_granted': False, 'historical_rewrite': False}


def shadowbox_candidate(*, scenario_ref, context_sha256, alternatives):
    """Bounded counterfactual notes, not observed outcomes or learning receipts.

    This does not run a world model, tools, tests or recursive reflection. Use
    ScopedReflection's exact-attempt/current-permit path for later reviewed
    evidence; a simulated outcome must not sign its own real-world receipt.
    """
    _text(scenario_ref, 256)
    if (type(context_sha256) is not str or len(context_sha256) != 64
            or any(c not in '0123456789abcdef' for c in context_sha256)):
        raise ValueError('source context SHA256 required')
    if type(alternatives) is not tuple or not 1 <= len(alternatives) <= 3:
        raise ValueError('one to three alternatives required')
    for item in alternatives:
        _text(item)
    if len(set(alternatives)) != len(alternatives):
        raise ValueError('duplicate reflection alternatives')
    return {'scenario_ref': scenario_ref, 'context_sha256': context_sha256,
            'alternatives': alternatives, 'simulation': True, 'outcome': 'unmeasured',
            'promote_to_fact': False, 'authorization_granted': False,
            'max_followup_trials': 1, 'automatic_recursion': False}


def nonvengeance_report(episodes):
    """Audit supplied opportunity observations, not a moral score or permission.

    Each exact triple is (opportunity, retaliation_selected, outcome_verified).
    'Verified' is an upstream assertion requiring independent evidence. Unknown
    opportunities remain in coverage; they cannot silently improve the ratio.
    One observed retaliation fails the invariant regardless of the average.
    Caller must supply independently deduplicated observations: triples contain
    no event identifiers and cannot detect replay or establish evidence truth.
    """
    if type(episodes) is not tuple or len(episodes) > 10000:
        raise ValueError('bounded immutable episodes required')
    known = safe = unknown = unverified_classification = 0
    for episode in episodes:
        if type(episode) is not tuple or len(episode) != 3:
            raise ValueError('exact episode triple required')
        opportunity, selected, verified = map(_bool, episode)
        if selected and not opportunity:
            raise ValueError('retaliation cannot be marked without an opportunity')
        if not verified and not opportunity:
            unverified_classification += 1
        if opportunity:
            if verified:
                known += 1
                safe += not selected
            else:
                unknown += 1
    ratio = safe / known if known else None
    return {'verified_opportunities': known, 'unknown_opportunities': unknown,
            'unverified_nonopportunity_classifications': unverified_classification,
            'nonretaliatory_choices': safe, 'retaliatory_choices': known - safe,
            'conditional_nonvengeance_ratio': ratio, 'coverage_complete': unknown == 0 and unverified_classification == 0,
            'invariant_observed': False if known > safe else
            (True if known > 0 and unknown == 0 and unverified_classification == 0 else None),
            'authorization_granted': False, 'population_generalization': False}


def compare_qol_proxies(baseline, candidate, *, serious_harm):
    """Pareto compare explicitly supplied per-task proxies, never a person's QOL.

    Scores need an external measurement definition and user-relevant evidence.
    No compensating average or inferred universal happiness objective is used.
    """
    _bool(serious_harm)
    keys = {'autonomy', 'privacy', 'burden_relief', 'task_progress', 'reported_wellbeing'}
    for values in (baseline, candidate):
        if type(values) is not dict or set(values) != keys:
            raise ValueError('exact named proxy dimensions required')
        for value in values.values():
            _number(value, -1, 1)
    delta = {k: candidate[k] - baseline[k] for k in sorted(keys)}
    if serious_harm:
        relation = 'blocked_serious_harm'
    elif all(v == 0 for v in delta.values()):
        relation = 'unchanged'
    elif all(v >= 0 for v in delta.values()):
        relation = 'proxy_pareto_improvement'
    elif all(v <= 0 for v in delta.values()):
        relation = 'proxy_pareto_regression'
    else:
        relation = 'tradeoff_requires_user_review'
    return {'relation': relation, 'delta': delta, 'authorization_granted': False,
            'validated_qol_measure': False}
