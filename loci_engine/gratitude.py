"""Opt-in recipient-owned received-value views over existing canonical records.

No writer, database, allocator, embedding, trust change or messaging. Server-owned
callbacks must independently verify receipt evidence and explicit recipient policy;
labels, hashes and callback result types do not establish truth or consent. Access
and permits are rechecked per invocation, not atomically with external services.
Returned information cannot be recalled after admission. Same-UID code is trusted.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import (Decimal, Context, localcontext, ROUND_HALF_EVEN,
                     InvalidOperation, DivisionByZero, Overflow)
import hashlib
import json
import math
import re
import time

from .tenant_access import AccessDenied
from .tenant_storage import Identity
from .reviewed_import import plan as plan_reviewed_import


@dataclass(frozen=True)
class ValueWeight:
    category: str
    unit: str
    weight: str


@dataclass(frozen=True)
class GratitudePolicy:
    identity: Identity
    revision: str
    weights: tuple[ValueWeight, ...]
    expires_at: float
    revoked: bool = False


@dataclass(frozen=True)
class BenefitPermit:
    identity: Identity
    record_id: str
    content_sha256: str
    policy_revision: str
    reviewer_ref: str
    consent_ref: str
    expires_at: float
    revoked: bool = False


def _arithmetic_context():
    # Do not inherit ambient precision, exponent bounds, rounding or traps.
    return Context(prec=100, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                   capitals=1, clamp=0, flags=[],
                   traps=[InvalidOperation, DivisionByZero, Overflow])


def _ref(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,127}', value):
        raise ValueError('bounded explicit reference required')
    return value


def _amount(value):
    # Exact bounded decimal strings: no NaN, exponent, sign, bool or float coercion.
    if type(value) is not str or not re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,12})?', value):
        raise ValueError('nonnegative bounded decimal string required')
    return Decimal(value)


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('finite timestamp required')
    return value


def _fresh(expiry, now):
    return _number(expiry) > now


def _json_unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON field')
        result[key] = value
    return result


def _unwrap_reviewed_receipt(raw, identity, record_id, now):
    """Reuse ReviewedImporter envelopes; decoding is not review or admission."""
    if type(raw) is not str or len(raw.encode('utf-8')) > 32768:
        raise ValueError('bounded serialized receipt required')
    envelope = json.loads(raw, object_pairs_hook=_json_unique)
    fields = {'source_sha256', 'json_pointer', 'text', 'event_time', 'observed_time',
              'owner', 'workspace', 'scope', 'reviewer_ref', 'consent_ref'}
    if type(envelope) is not dict or set(envelope) != fields:
        return raw, None  # Existing raw schema1 receipts retain their strict validator.
    if (envelope['owner'], envelope['workspace'], envelope['scope']) != (
            identity.principal, identity.workspace, identity.scope):
        raise AccessDenied('reviewed source recipient mismatch')
    packet = {k: envelope[k] for k in ('owner', 'workspace', 'scope', 'reviewer_ref', 'consent_ref')}
    packet['review_status'] = 'approved'
    packet['claims'] = [{k: envelope[k] for k in
                         ('source_sha256', 'json_pointer', 'text', 'event_time', 'observed_time')} |
                        {'expected_parent': None}]
    prepared = plan_reviewed_import(packet)
    if prepared['records'][0]['record_id'] != record_id:
        raise ValueError('reviewed source anchor does not match canonical record ID')
    observed = datetime.fromisoformat(envelope['observed_time'].replace('Z', '+00:00')).timestamp()
    event = envelope['event_time']
    if not 0 <= observed <= now:
        raise ValueError('reviewed source observation must precede view time')
    if event is not None:
        event = datetime.fromisoformat(event.replace('Z', '+00:00')).timestamp()
        if not 0 <= event <= observed:
            raise ValueError('reviewed source event must precede observation')
    return envelope['text'], {k: v for k, v in envelope.items() if k != 'text'}


def _receipt(raw, identity, now):
    if type(raw) is not str or len(raw.encode('utf-8')) > 32768:
        raise ValueError('bounded serialized receipt required')
    r = json.loads(raw, object_pairs_hook=_json_unique)
    fields = {'schema', 'recipient', 'benefit_id', 'contribution_id', 'task_id',
              'outcome_ref', 'acknowledgment_ref', 'provenance_ref', 'category',
              'occurred_at', 'observed_at', 'values', 'attribution', 'qualitative'}
    if type(r) is not dict or set(r) != fields or type(r['schema']) is not int or r['schema'] != 1:
        raise ValueError('exact receipt schema required')
    if r['recipient'] != {'principal': identity.principal, 'workspace': identity.workspace, 'scope': identity.scope}:
        raise AccessDenied('recipient binding mismatch')
    for name in ('benefit_id', 'contribution_id', 'task_id', 'outcome_ref',
                 'acknowledgment_ref', 'provenance_ref', 'category'):
        _ref(r[name])
    if not 0 <= _number(r['occurred_at']) <= _number(r['observed_at']) <= now:
        raise ValueError('received and observed evidence must precede view time')
    if type(r['qualitative']) is not str or len(r['qualitative']) > 2000:
        raise ValueError('bounded qualitative acknowledgment required')
    if type(r['values']) is not list or len(r['values']) > 16:
        raise ValueError('bounded value dimensions required')
    units = set()
    for value in r['values']:
        if type(value) is not dict or set(value) != {'unit', 'quantity'}:
            raise ValueError('exact value fields required')
        unit = _ref(value['unit'])
        if unit in units:
            raise ValueError('duplicate unit')
        units.add(unit)
        _amount(value['quantity'])
    if not r['values'] and not r['qualitative'].strip():
        raise ValueError('quantitative or qualitative recognition required')
    if type(r['attribution']) is not list or len(r['attribution']) > 32:
        raise ValueError('bounded attribution required')
    shares = Decimal(0)
    roles = set()
    for item in r['attribution']:
        if type(item) is not dict or set(item) != {'contributor', 'role', 'share'}:
            raise ValueError('exact attribution fields required')
        key = (_ref(item['contributor']), _ref(item['role']))
        if key in roles:
            raise ValueError('duplicate contributor role')
        roles.add(key)
        with localcontext(_arithmetic_context()):
            shares += _amount(item['share'])
    if shares > 1:
        raise ValueError('attribution shares must conserve received value')
    return r


class ReceivedValueView:
    """Read selected current receipts; selection is not a complete-history claim.

    Access must be the application's trusted TenantAccess. Policy and review
    callbacks are constructor dependencies, never request fields. Review must
    check independent outcome evidence, recipient acknowledgment, canonical event
    identity/valuation and current consent for this exact content and policy.
    No caller-provided verified=True, email, admin role or Nomic score is accepted.
    Failed or conflicting evidence aborts the entire view without partial output.
    """
    def __init__(self, access, *, policy, review, clock=time.time):
        if not all(callable(c) for c in (policy, review, clock)):
            raise TypeError('trusted policy, review and clock required')
        self.access, self.policy, self.review, self.clock = access, policy, review, clock

    def summarize(self, credential, workspace, scope, record_ids):
        if type(record_ids) not in (tuple, list) or not 1 <= len(record_ids) <= 100:
            raise ValueError('one to one hundred explicit records required')
        ids = tuple(record_ids)  # Caller mutation cannot expand the admitted selection.
        for rid in ids:
            _ref(rid)
        ids = tuple(dict.fromkeys(ids))
        identity = self.access.authorized_identity(credential, workspace, scope, 'gratitude')
        policy = self.policy(identity)
        now = _number(self.clock())
        if (type(policy) is not GratitudePolicy or policy.identity != identity
                or policy.revoked is not False or not _fresh(policy.expires_at, now)
                or type(policy.weights) is not tuple or len(policy.weights) > 128):
            raise AccessDenied('current exact recipient policy required')
        _ref(policy.revision)
        weights = {}
        for w in policy.weights:
            if type(w) is not ValueWeight:
                raise ValueError('explicit recipient weights required')
            key = (_ref(w.category), _ref(w.unit))
            if key in weights:
                raise ValueError('duplicate policy dimension')
            weights[key] = _amount(w.weight)
        receipts, benefits, events, admissions = [], {}, {}, []
        for rid in ids:
            raw = self.access.get(credential, workspace, scope, rid, expected_identity=identity)
            decoded, source = _unwrap_reviewed_receipt(raw, identity, rid, now)
            r = _receipt(decoded, identity, now)
            digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()
            permit = self.review(identity, rid, digest, policy.revision)
            checked_at = _number(self.clock())
            if (type(permit) is not BenefitPermit or permit.identity != identity
                    or permit.record_id != rid or permit.content_sha256 != digest
                    or permit.policy_revision != policy.revision or permit.revoked is not False
                    or not _fresh(permit.expires_at, checked_at)):
                raise AccessDenied('current exact reviewed benefit permit required')
            _ref(permit.reviewer_ref)
            _ref(permit.consent_ref)
            admissions.append(permit)
            # Canonical JSON equality ignores whitespace/field order, never content differences.
            canonical = json.dumps(r, sort_keys=True, separators=(',', ':'), allow_nan=False)
            event = (r['task_id'], r['outcome_ref'])
            if r['benefit_id'] in benefits:
                if benefits[r['benefit_id']] != canonical:
                    raise ValueError('conflicting benefit copies require reviewed reconciliation')
                continue
            if event in events:
                raise ValueError('same incremental outcome under different benefit IDs')
            benefits[r['benefit_id']], events[event] = canonical, r['benefit_id']
            receipts.append((r, rid, digest, source))
        # Recheck callbacks/content before returning; this is not a distributed
        # transaction or a guarantee against changes after final admission.
        if self.policy(identity) != policy:
            raise AccessDenied('recipient policy changed')
        for permit in admissions:
            if self.review(identity, permit.record_id, permit.content_sha256, policy.revision) != permit:
                raise AccessDenied('benefit review changed')
            latest = self.access.get(credential, workspace, scope, permit.record_id, expected_identity=identity)
            if type(latest) is not str or hashlib.sha256(latest.encode('utf-8')).hexdigest() != permit.content_sha256:
                raise AccessDenied('receipt changed during view')
        if self.access.authorized_identity(credential, workspace, scope, 'gratitude') != identity:
            raise AccessDenied('identity changed')
        end = _number(self.clock())
        if end < now or not _fresh(policy.expires_at, end) or any(not _fresh(p.expires_at, end) for p in admissions):
            raise AccessDenied('view admission expired')
        with localcontext(_arithmetic_context()):  # Bounded decimal inputs/record count keep arithmetic exact.
            totals, rows = {}, []
            for r, rid, digest, source in receipts:
                dimensions = []
                shares = sum((_amount(a['share']) for a in r['attribution']), Decimal(0))
                for value in r['values']:
                    unit = value['unit']
                    key = (r['category'], unit)
                    if key not in weights:
                        raise ValueError('missing explicit recipient weight')
                    weighted = _amount(value['quantity']) * weights[key]
                    allocated = []
                    for a in r['attribution']:
                        amount = weighted * _amount(a['share'])
                        k = (a['contributor'], a['role'], r['category'], unit)
                        totals[k] = totals.get(k, Decimal(0)) + amount
                        allocated.append({**a, 'weighted_value': format(amount, 'f')})
                    dimensions.append({**value, 'weight': format(weights[key], 'f'),
                                       'weighted_value': format(weighted, 'f'),
                                       'attribution': allocated,
                                       'unattributed_value': format(weighted * (1-shares), 'f')})
                rows.append({'record_id': rid, 'content_sha256': digest,
                             'receipt': r, 'dimensions': dimensions, 'reviewed_source': source})
            return {'identity': json.loads(identity.binding)[1:], 'policy_revision': policy.revision,
                    'as_of': now, 'benefits': rows,
                    'totals': [{'contributor': k[0], 'role': k[1], 'category': k[2],
                                'unit': k[3], 'weighted_value': format(v, 'f')}
                               for k, v in sorted(totals.items())],
                    'complete_history': False, 'repayment_obligation': False}
