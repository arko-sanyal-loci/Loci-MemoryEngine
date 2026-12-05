"""Opt-in attempt-bound reflection candidates, never automatic fact promotion.

No model calls, global cache, expiry deletion, history scan or runtime wiring.
Trusted server-owned identity/policy, receipt-key and exact-permit lookups must be
provisioned separately. Signatures attest a runner's statement, not causal truth.
External revocation is not atomic with the already-admitted SQLite transaction.
"""
from dataclasses import dataclass, replace
import hashlib
import hmac
import json
import math
import re
import time

from .tenant_access import AccessDenied, AccessPolicy, Grant, TenantAccess, VerifiedSession


class EvidenceDenied(AccessDenied):
    """An external attestation or exact current review permit is unavailable."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _label(value):
    return (type(value) is str and 1 <= len(value.encode('utf-8')) <= 256
            and not any(ord(c) < 32 or ord(c) == 127 for c in value))


def _sha(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def _time(value):
    return type(value) in (int, float) and math.isfinite(value)


def _snapshot(value, limit=32768):
    raw = canonical(value)
    if len(raw.encode()) > limit:
        raise ValueError('reflection/receipt exceeds bounded JSON size')
    return json.loads(raw)


def _reflection(value):
    fields = {'goal_id', 'task_id', 'step_type', 'attempt_id', 'contract_sha256',
              'artifact_sha256', 'suite_sha256', 'what_did', 'how_better', 'lesson'}
    if type(value) is not dict or set(value) != fields:
        raise ValueError('exact reflection fields required')
    for name in ('goal_id', 'task_id', 'step_type', 'attempt_id'):
        if not _label(value[name]):
            raise ValueError('bounded exact attempt labels required')
    for name in ('contract_sha256', 'artifact_sha256', 'suite_sha256'):
        if not _sha(value[name]):
            raise ValueError('artifact, contract and suite hashes required')
    for name in ('what_did', 'how_better', 'lesson'):
        if type(value[name]) is not str or not 1 <= len(value[name].encode('utf-8')) <= 8192:
            raise ValueError('bounded nonempty reflection text required')
    return value


def record_id(reflection):
    """Exact attempt key; corrections append under an explicit current parent."""
    value = _reflection(_snapshot(reflection))
    return 'reflection:' + digest([value[k] for k in
                                  ('goal_id', 'task_id', 'step_type', 'attempt_id')])


@dataclass(frozen=True)
class ReflectionPermit:
    principal: str
    workspace: str
    scope: str
    issuer: str
    subject: str
    record_id: str
    revision_id: str
    receipt_sha256: str
    reviewer_ref: str
    consent_ref: str
    expires_at: float
    revoked: bool = False


def _check_permit(permit, expected, now):
    if (type(permit) is not ReflectionPermit
            or any(type(getattr(permit, k)) is not str or getattr(permit, k) != v
                   for k, v in expected.items())
            or permit.revoked is not False or not _label(permit.reviewer_ref)
            or not _label(permit.consent_ref) or not _time(now)
            or not _time(permit.expires_at) or permit.expires_at <= now):
        raise EvidenceDenied('current exact reflection review permit required')


class HMACOutcomeVerifier:
    """Verify a purpose-separated runner receipt with a fresh scoped key lookup.

key_lookup(signer, identity) is a trusted revocable server dependency, returning
at least32 secret bytes or None. Keep signing keys outside agent/model/runtime
request data. This adapter neither runs tests nor supplies a signer/key service.
Use asymmetric verification instead if the consumer must not possess signing keys.
"""
    DOMAIN = b'arc.reflection.outcome.v1\x00'

    def __init__(self, key_lookup, *, clock=time.time):
        if not callable(key_lookup) or not callable(clock):
            raise TypeError('trusted current key lookup and clock required')
        self.key_lookup, self.clock = key_lookup, clock

    def __call__(self, envelope, identity):
        try:
            envelope = _snapshot(envelope)
            if type(envelope) is not dict or set(envelope) != {'payload', 'signature'}:
                raise ValueError('signed envelope required')
            payload, signature = envelope['payload'], envelope['signature']
            fields = {'format', 'signer', 'receipt_id', 'binding', 'issued_at',
                      'expires_at', 'evidence_sha256', 'total', 'passed', 'failed',
                      'skipped', 'errors'}
            if (type(payload) is not dict or set(payload) != fields
                    or payload['format'] != 'arc.reflection.outcome.v1'
                    or not _label(payload['signer']) or not _label(payload['receipt_id'])
                    or type(payload['binding']) is not dict
                    or not _sha(payload['evidence_sha256']) or not _sha(signature)):
                raise ValueError('invalid outcome schema')
            counts = [payload[k] for k in ('total', 'passed', 'failed', 'skipped', 'errors')]
            if (any(type(n) is not int or not 0 <= n <= 1000000 for n in counts)
                    or counts[0] != sum(counts[1:])):
                raise ValueError('consistent integer outcome counts required')
            key = self.key_lookup(payload['signer'], identity)
            if type(key) is not bytes or len(key) < 32:
                raise ValueError('current runner key required')
            expected = hmac.new(key, self.DOMAIN + canonical(payload).encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                raise ValueError('signature mismatch')
            now = self.clock()
            issued, expires = payload['issued_at'], payload['expires_at']
            if (not _time(now) or not _time(issued) or not _time(expires)
                    or issued > now or expires <= now or not 0 < expires - issued <= 3600):
                raise ValueError('current bounded receipt lifetime required')
            return payload
        except Exception as exc:
            raise EvidenceDenied('current authenticated outcome required') from exc


class ScopedReflection:
    """Store exact-attempt candidates in the existing authorized tenant store.

The additional reflect grant is required alongside get/put. A separate exact
ReflectionPermit is mandatory when attaching outcome evidence. No role/admin
shortcut, owner field, list-all API, model execution or automatic knowledge write.
"""
    def __init__(self, access, *, verify_outcome, authorize_outcome):
        if (type(access) is not TenantAccess or not callable(verify_outcome)
                or not callable(authorize_outcome)):
            raise TypeError('TenantAccess and trusted outcome/permit verifiers required')
        self.access = access
        self.verify_outcome, self.authorize_outcome = verify_outcome, authorize_outcome

    def _bound(self, credential, workspace, scope):
        # Explicitly pin issuer/sub, not merely an alias to the same principal.
        try:
            session = self.access.verify(credential)
        except Exception as exc:
            raise AccessDenied('verified session unavailable') from exc
        if type(session) is not VerifiedSession:
            raise AccessDenied('verified session required')
        binding = (session.issuer, session.subject)

        def verify(token):
            current = self.access.verify(token)
            if type(current) is not VerifiedSession or (current.issuer, current.subject) != binding:
                raise AccessDenied('verified session binding changed')
            return current

        def policy(issuer, subject, selected_workspace):
            current = self.access.policy(issuer, subject, selected_workspace)
            if type(current) is not AccessPolicy or type(current.grants) is not tuple:
                raise AccessDenied('current reflection policy required')
            deadlines = [g.expires_at for g in current.grants
                         if type(g) is Grant and g.principal == current.principal
                         and g.workspace == workspace and g.scope == scope
                         and g.operation == 'reflect' and g.revoked is False
                         and _time(g.expires_at)]
            if not deadlines or not _time(current.membership_expires_at):
                raise AccessDenied('exact reflection grant required')
            # Enforce reflect plus get/put from the SAME policy snapshot. Cap
            # membership so TenantAccess's post-callback clock also checks the
            # reflect expiry, rather than remembering an earlier valid grant.
            return replace(current, membership_expires_at=min(
                current.membership_expires_at, max(deadlines)))

        bound = TenantAccess(self.access.root, verify=verify,
                             policy=policy, clock=self.access.clock)
        identity = bound.authorized_identity(credential, workspace, scope, 'reflect')
        return bound, identity, binding

    @staticmethod
    def _admit(bound, identity, credential):
        current = bound.authorized_identity(credential, identity.workspace, identity.scope, 'reflect')
        if current != identity:
            raise AccessDenied('reflection principal changed')

    @staticmethod
    def _binding(identity, session_binding):
        return {'principal': identity.principal, 'workspace': identity.workspace,
                'scope': identity.scope, 'issuer': session_binding[0], 'subject': session_binding[1]}

    def record(self, credential, workspace, scope, reflection, *, expected_parent=None):
        value = _reflection(_snapshot(reflection))
        rid = record_id(value)
        bound, identity, session_binding = self._bound(credential, workspace, scope)
        if expected_parent is not None:
            previous = self._read(bound, identity, session_binding, credential, rid)
            if previous is None or previous[0]['revision_id'] != expected_parent:
                raise EvidenceDenied('correction requires the exact bound current revision')
        data = {'format': 'arc.reflection.candidate.v1',
                'binding': self._binding(identity, session_binding),
                'reflection': value, 'epistemic_status': 'candidate', 'outcome': None}
        self._admit(bound, identity, credential)
        revision = bound.put(credential, workspace, scope, rid, canonical(data),
                             expected_parent=expected_parent, expected_identity=identity)
        return {'record_id': rid, 'revision_id': revision}

    def _read(self, bound, identity, session_binding, credential, rid):
        if type(rid) is not str or not re.fullmatch('reflection:[0-9a-f]{64}', rid):
            raise ValueError('exact reflection record ID required')
        row = bound.get_record(credential, identity.workspace, identity.scope, rid,
                               expected_identity=identity)
        if row is None:
            return None
        data = json.loads(row['value'])
        if (type(data) is not dict or set(data) != {'format', 'binding', 'reflection', 'epistemic_status', 'outcome'}
                or data['format'] != 'arc.reflection.candidate.v1'
                or data['binding'] != self._binding(identity, session_binding)
                or data['epistemic_status'] != 'candidate'
                or record_id(data['reflection']) != rid):
            raise AccessDenied('reflection record binding invalid')
        return row, data

    def read(self, credential, workspace, scope, rid):
        """Current candidate and historical receipt data, never current authority."""
        bound, identity, session_binding = self._bound(credential, workspace, scope)
        result = self._read(bound, identity, session_binding, credential, rid)
        self._admit(bound, identity, credential)
        # Recheck get authorization after reading, without retrieving history.
        if bound.authorized_identity(credential, workspace, scope, 'get') != identity:
            raise AccessDenied('reflection principal changed')
        if result is None:
            return None
        row, data = result
        return {'record_id': rid, 'revision_id': row['revision_id'], 'candidate': data,
                'historical_evidence_only': True, 'production_admission': False}

    def attach_outcome(self, credential, workspace, scope, rid, *, expected_parent, receipt):
        envelope = _snapshot(receipt)
        receipt_sha = digest(envelope)
        bound, identity, session_binding = self._bound(credential, workspace, scope)
        result = self._read(bound, identity, session_binding, credential, rid)
        if result is None:
            raise EvidenceDenied('current reflection required')
        row, data = result
        if row['revision_id'] != expected_parent or data['outcome'] is not None:
            raise EvidenceDenied('exact current unattested revision required')
        ref = data['reflection']
        binding = self._binding(identity, session_binding) | {
            'record_id': rid, 'revision_id': row['revision_id'],
            'content_sha256': row['content_sha256'], 'lesson_sha256': digest(ref['lesson']),
            **{k: ref[k] for k in ('goal_id', 'task_id', 'step_type', 'attempt_id',
                                   'contract_sha256', 'artifact_sha256', 'suite_sha256')}}
        payload = _snapshot(self.verify_outcome(_snapshot(envelope), identity))
        if type(payload) is not dict or payload.get('binding') != binding:
            raise EvidenceDenied('outcome does not bind the exact candidate and attempt')
        permit = self.authorize_outcome(identity, rid, row['revision_id'], receipt_sha)
        now = self.access.clock()
        expected = self._binding(identity, session_binding) | {
            'record_id': rid, 'revision_id': row['revision_id'], 'receipt_sha256': receipt_sha}
        _check_permit(permit, expected, now)
        # Fresh verifier/key lookup after the external review callback. Snapshot
        # prevents callbacks mutating the original request to substitute a target.
        if canonical(_snapshot(self.verify_outcome(_snapshot(envelope), identity))) != canonical(payload):
            raise EvidenceDenied('outcome changed during admission')
        self._admit(bound, identity, credential)
        # Receipt/key and policy callbacks can revoke the separate review permit.
        # Fetch it again after those callbacks; do not reuse an earlier approval.
        current_permit = self.authorize_outcome(identity, rid, row['revision_id'], receipt_sha)
        _check_permit(current_permit, expected, self.access.clock())
        if current_permit != permit:
            raise EvidenceDenied('exact reflection permit changed during admission')
        now = self.access.clock()
        if not _time(now) or permit.expires_at <= now or payload['expires_at'] <= now:
            raise EvidenceDenied('outcome/permit expired during admission')
        data['outcome'] = {'receipt': envelope, 'receipt_sha256': receipt_sha,
                           'reviewer_ref': permit.reviewer_ref, 'consent_ref': permit.consent_ref,
                           'tested_attempt_only': True}
        # TenantAccess reads its clock after the final policy callback. Carry
        # both evidence deadlines into that read, so a slow final lookup cannot
        # admit an expired receipt/permit. External key/policy revocation remains
        # a separately documented admission race, not a cross-service transaction.
        deadline = min(permit.expires_at, payload['expires_at'])

        def admission_clock():
            current = self.access.clock()
            if not _time(current) or current >= deadline:
                raise EvidenceDenied('outcome/permit expired before storage admission')
            return current

        writer = TenantAccess(bound.root, verify=bound.verify, policy=bound.policy,
                              clock=admission_clock)
        revision = writer.put(credential, workspace, scope, rid, canonical(data),
                              expected_parent=expected_parent, expected_identity=identity)
        return {'record_id': rid, 'revision_id': revision, 'epistemic_status': 'candidate',
                'production_admission': False}
