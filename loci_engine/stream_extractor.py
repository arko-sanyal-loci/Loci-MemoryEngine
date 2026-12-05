"""Opt-in completed-text ingestion into canonical scoped storage.

Server-owned identity/purpose callbacks are required; never instantiate from request
policy fields. Serialized single-turn instances, no provider/camera/transport wiring.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import re

from .tenant_access import AccessDenied, AccessPolicy, TenantAccess, VerifiedSession


def _label(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value):
        raise ValueError('bounded opaque identifier required')


def _future(value, now):
    return type(value) in (int, float) and math.isfinite(value) and value > now


@dataclass(frozen=True)
class StreamPermit:
    """Authoritative consent epoch, not a client-supplied authorization flag."""
    principal: str
    workspace: str
    scope: str
    issuer: str
    subject: str
    stream_id: str
    consent_ref: str
    epoch: int
    expires_at: float
    payload_sha256: str | None = None
    purpose: str = 'completed_stream_source_ingestion'
    revoked: bool = False


class ScopedStreamExtractor:
    """Bounded UTF-8 assembly followed by one create-only canonical write.

    authorize(identity, (issuer,subject), stream_id, payload_sha256) must check
    current explicit source-storage consent. It must return a StreamPermit bound
    to that exact payload hash (None during assembly), including third-party data
    handling. Never send source bytes to a model merely to obtain this permit.
    External policy revocation and SQLite commits are not one atomic transaction.
    """
    def __init__(self, access, *, authorize, workspace, scope, stream_id, role,
                 max_bytes=65536, max_chunks=4096):
        if type(access) is not TenantAccess or not callable(authorize):
            raise TypeError('canonical TenantAccess and trusted purpose callback required')
        _label(stream_id)
        if type(role) is not str or role not in ('user', 'assistant', 'tool'):
            raise ValueError('attributed role required, not an ownership claim')
        if type(max_bytes) is not int or not 1 <= max_bytes <= 65536:
            raise ValueError('max_bytes must be within 1..65536')
        if type(max_chunks) is not int or not 1 <= max_chunks <= 4096:
            raise ValueError('max_chunks must be within 1..4096')
        self.access, self.authorize = access, authorize
        self.workspace, self.scope, self.stream_id, self.role = workspace, scope, stream_id, role
        self.max_bytes, self.max_chunks = max_bytes, max_chunks
        self._buffer = bytearray()
        self._sequence = 0
        self._state = 'new'
        self._pair = self._identity = self._permit = None
        self._payload_hash = None

    def _verify(self, credential):
        session = self.access.verify(credential)
        now = self.access.clock()
        if (type(now) not in (int, float) or not math.isfinite(now)
                or type(session) is not VerifiedSession or not _future(session.expires_at, now)):
            raise AccessDenied('current session required')
        pair = (session.issuer, session.subject)
        if self._pair is not None and pair != self._pair:
            raise AccessDenied('stream issuer/subject changed')
        self._pair = pair
        return session

    def _admit(self, credential):
        permit = self.authorize(self._identity, self._pair, self.stream_id, self._payload_hash)
        now = self.access.clock()
        if (type(permit) is not StreamPermit
                or (permit.principal, permit.workspace, permit.scope) != (self._identity.principal, self._identity.workspace, self._identity.scope)
                or (permit.issuer, permit.subject) != self._pair
                or permit.stream_id != self.stream_id or permit.payload_sha256 != self._payload_hash
                or permit.purpose != 'completed_stream_source_ingestion' or permit.revoked is not False
                or type(permit.epoch) is not int or permit.epoch < 1
                or type(now) not in (int, float) or not math.isfinite(now)
                or not _future(permit.expires_at, now)):
            raise AccessDenied('current exact source-storage consent required')
        try:
            _label(permit.consent_ref)
        except ValueError:
            raise AccessDenied('valid consent reference required') from None
        if self._permit is not None:
            # A revoke/regrant or replacement consent cannot revive an active turn.
            fields = ('principal','workspace','scope','issuer','subject','stream_id',
                      'consent_ref','epoch','expires_at','purpose','revoked')
            if any(getattr(permit,k) != getattr(self._permit,k) for k in fields):
                raise AccessDenied('stream consent epoch changed')
        self._verify(credential)  # callback may have changed the authenticated account
        if not _future(permit.expires_at, self.access.clock()):
            raise AccessDenied('consent expired during admission')
        return permit

    def _bound(self, credential):
        def policy(issuer, subject, workspace):
            p = self.access.policy(issuer, subject, workspace)
            if type(p) is not AccessPolicy:
                raise AccessDenied('current policy required')
            if self._identity is not None:
                if p.principal != self._identity.principal:
                    raise AccessDenied('stream principal changed')
                self._admit(credential)
                if self.access.policy(issuer, subject, workspace) != p:
                    raise AccessDenied('policy changed during purpose admission')
            self._verify(credential)
            return p
        return TenantAccess(self.access.root, verify=self._verify, policy=policy, clock=self.access.clock)

    def start(self, credential):
        if self._state != 'new':
            raise ValueError('one stream lifecycle per instance')
        try:
            self._identity = self._bound(credential).authorized_identity(
                credential, self.workspace, self.scope, 'put')
            self._permit = self._admit(credential)
            # Recheck membership after the purpose callback, without opening storage.
            self._bound(credential).authorized_identity(credential, self.workspace, self.scope, 'put')
            self._state = 'active'
        except Exception:
            self.cancel()
            raise

    def feed(self, credential, sequence, chunk):
        if self._state != 'active':
            raise ValueError('active stream required')
        try:
            if (type(sequence) is not int or sequence != self._sequence
                    or self._sequence >= self.max_chunks or type(chunk) is not bytes
                    or not chunk or len(chunk) > 4096
                    or len(self._buffer) + len(chunk) > self.max_bytes):
                raise ValueError('ordered bounded nonempty byte chunks required')
            self._bound(credential).authorized_identity(credential, self.workspace, self.scope, 'put')
            self._buffer.extend(chunk)
            self._sequence += 1
        except Exception:
            self.cancel()
            raise

    def complete(self, credential):
        if self._state != 'active':
            raise ValueError('active stream required; do not automatically replay')
        try:
            content = self._buffer.decode('utf-8', errors='strict')
            if not content or not content.strip():
                raise ValueError('nonempty completed UTF-8 source required')
            self._payload_hash = hashlib.sha256(self._buffer).hexdigest()
            self._bound(credential).authorized_identity(credential, self.workspace, self.scope, 'put')
            record_id = 'stream_' + hashlib.sha256(self.stream_id.encode()).hexdigest()
            value = json.dumps({'format':'loci.stream-source.v1', 'stream_id':self.stream_id,
                'role':self.role, 'content':content, 'payload_sha256':self._payload_hash,
                'consent_ref':self._permit.consent_ref, 'consent_epoch':self._permit.epoch,
                'source_trust':'untrusted_attributed_text', 'fact_promotion':False},
                sort_keys=True, separators=(',',':'), ensure_ascii=True)
            # No get/history authority, no overwrite, no implicit shared-store route.
            self._state = 'write_attempted'
            try:
                revision = self._bound(credential).put(credential, self.workspace, self.scope,
                    record_id, value, expected_identity=self._identity, expected_parent=None)
                if type(revision) is not str or not re.fullmatch('[0-9a-f]{32}', revision):
                    raise ValueError('write acknowledgement unavailable')
            except Exception:
                return {'status':'write_outcome_unknown', 'record_id':record_id,
                        'requires_reconciliation':True, 'persisted':None}
            self._state = 'completed'
            return {'status':'ingested_source', 'record_id':record_id, 'revision_id':revision,
                    'content_sha256':hashlib.sha256(value.encode()).hexdigest(),
                    'payload_sha256':self._payload_hash, 'persisted':True, 'fact_promotion':False}
        finally:
            self._buffer.clear()
            if self._state == 'active':
                self._state = 'cancelled'

    def cancel(self):
        """Discard buffered bytes; Python memory is not guaranteed securely erased."""
        self._buffer.clear()
        self._state = 'cancelled'
