"""Opt-in deterministic adapter; no OAuth/JWT implementation or live wiring.

Verifier and policy callbacks are trusted server-owned dependencies, never request
fields. The verifier must validate issuer, signature, audience, expiry and session
revocation using its actual identity provider. Policy lookup must return current
membership and consent grants from an authoritative source on EVERY call.
This module stores no policy and makes no network calls. It cannot secure code
running with the same OS UID, or recall data from an already admitted operation.
"""
from dataclasses import dataclass
import math
import time
from typing import Callable

from .tenant_storage import Identity, TenantStore


class AccessDenied(PermissionError):
    """Credential or exact policy authorization failed."""


def _label(value):
    return type(value) is str and 0 < len(value) <= 512 and not any(ord(c) < 32 for c in value)


def _future(value, now):
    return type(value) in (int, float) and math.isfinite(value) and value > now


@dataclass(frozen=True)
class VerifiedSession:
    issuer: str
    subject: str
    expires_at: float


@dataclass(frozen=True)
class Grant:
    principal: str
    workspace: str
    scope: str
    operation: str
    expires_at: float
    revoked: bool = False


@dataclass(frozen=True)
class AccessPolicy:
    # Returned only by a trusted server-side mapping lookup, not a profile/email.
    issuer: str
    subject: str
    principal: str
    workspace: str
    member: bool
    membership_expires_at: float
    revoked: bool
    grants: tuple[Grant, ...]


class TenantAccess:
    """Wrap get/get_record/put/history of the authenticated principal's own store.

    No caller-selected owner, wildcard grants, role/admin shortcut, migration,
    embedding, export or grant-writing API. Personal grants must represent real
    explicit consent for the exact operation, as established by the policy owner.
    Fresh checks occur immediately before storage admission, not atomically with
    an external policy service. Deployments needing stronger cancellation must
    supply transactional admission at that service boundary.
    """
    def __init__(self, root, *, verify: Callable, policy: Callable, clock=time.time):
        if not callable(verify) or not callable(policy) or not callable(clock):
            raise TypeError('trusted verifier, policy lookup and clock required')
        self.root, self.verify, self.policy, self.clock = root, verify, policy, clock

    def _store(self, credential, workspace, scope, operation):
        if not _label(workspace) or scope not in ('work', 'personal') or type(scope) is not str:
            raise AccessDenied('invalid scope or workspace')
        try:
            session = self.verify(credential)
            if type(session) is not VerifiedSession or not _label(session.issuer) or not _label(session.subject):
                raise AccessDenied('verified session required')
            policy = self.policy(session.issuer, session.subject, workspace)
            # Read time after callbacks: a slow verifier/lookup cannot reuse an
            # expiry check taken before it began.
            now = self.clock()
            if type(now) not in (int,float) or not math.isfinite(now):
                raise AccessDenied('invalid authorization clock')
            if not _future(session.expires_at, now) or type(policy) is not AccessPolicy:
                raise AccessDenied('session or policy unavailable')
            if (policy.issuer != session.issuer or policy.subject != session.subject
                    or policy.workspace != workspace or policy.member is not True
                    or policy.revoked is not False or not _future(policy.membership_expires_at, now)
                    or type(policy.grants) is not tuple):
                raise AccessDenied('membership or subject denied')
            identity = Identity(policy.principal, workspace, scope)
            if not any(type(g) is Grant and g.principal == identity.principal
                       and g.workspace == workspace and g.scope == scope
                       and g.operation == operation and g.revoked is False
                       and _future(g.expires_at, now) for g in policy.grants):
                raise AccessDenied('exact current grant required')
            return TenantStore(self.root, identity)
        except AccessDenied:
            raise
        except Exception as exc:
            raise AccessDenied('authorization unavailable') from exc

    def authorized_identity(self, credential, workspace, scope, operation):
        """Fresh authorization without opening/creating storage."""
        return self._store(credential,workspace,scope,operation).identity

    def _bound_store(self, credential, workspace, scope, operation, expected_identity):
        store = self._store(credential,workspace,scope,operation)
        if expected_identity is not None and store.identity != expected_identity:
            raise AccessDenied('authenticated identity changed')
        return store

    def get(self, credential, workspace, scope, record_id, *, expected_identity=None):
        return self._bound_store(credential,workspace,scope,'get',expected_identity).get(record_id,personal_consent=scope=='personal')

    def get_record(self, credential, workspace, scope, record_id, *, expected_identity=None, existing_only=False):
        """Current revision metadata uses the exact get grant, never history.

        Trusted existing_only mode refuses store creation; it adds no authority.
        """
        if type(existing_only) is not bool:
            raise AccessDenied('explicit existing-only mode required')
        return self._bound_store(credential,workspace,scope,'get',expected_identity).get_record(record_id,personal_consent=scope=='personal',existing_only=existing_only)

    def history(self, credential, workspace, scope, record_id, *, expected_identity=None):
        return self._bound_store(credential,workspace,scope,'history',expected_identity).history(record_id,personal_consent=scope=='personal')

    def put(self, credential, workspace, scope, record_id, value, *, expected_identity=None, **kwargs):
        if set(kwargs) - {'expected_parent'}:
            raise AccessDenied('unsupported write options')
        return self._bound_store(credential,workspace,scope,'put',expected_identity).put(record_id,value,personal_consent=scope=='personal',**kwargs)
