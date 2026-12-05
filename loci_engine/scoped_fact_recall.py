"""Opt-in exact fact bundles over TenantAccess; no search, models or live wiring.

Each (entity, attribute) has its own canonical append-only record stream. Current
storage revisions, never heat/similarity/timestamps, identify the current claim.
Assertions are not truth attestations. Trusted writers must record conflicts.
Final rereads detect changes observed during preparation; they cannot make
multiple SQLite reads and external consent one atomic transaction.
"""
import hashlib
import json
import re

from .tenant_access import AccessDenied, TenantAccess, VerifiedSession


class FactRecallDenied(AccessDenied):
    """No partial context is returned for invalid or changing evidence."""


def _label(value):
    try:
        return (type(value) is str and 1 <= len(value.encode('utf-8')) <= 256
                and not any(ord(c) < 32 or ord(c) == 127 for c in value))
    except UnicodeError:
        return False


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False)


def fact_record_id(entity_id, attribute_id):
    """Exact labels, without case folding, alias inference or owner selection."""
    if not _label(entity_id) or not _label(attribute_id):
        raise ValueError('bounded exact entity and attribute labels required')
    return 'fact-v1:' + hashlib.sha256(_canonical([entity_id, attribute_id]).encode()).hexdigest()


def fact_value(entity_id, attribute_id, *, state, text):
    """Pure wire formatter, NOT a writer, review permit or truth validator."""
    fact_record_id(entity_id, attribute_id)
    if (state == 'asserted' and type(state) is str and type(text) is str
            and 1 <= len(text.encode('utf-8')) <= 8192):
        pass
    elif type(state) is str and state in ('conflicted', 'withdrawn') and text is None:
        pass
    else:
        raise ValueError('bounded assertion text or explicit unavailable state required')
    return _canonical({'schema': 'loci.fact.v1', 'entity_id': entity_id,
                       'attribute_id': attribute_id, 'state': state, 'text': text})


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate fact JSON key')
        result[key] = value
    return result


def _constant(_):
    raise ValueError('nonfinite fact JSON')


def _decode(row, entity, attribute):
    if row is None:
        return None
    try:
        rid = fact_record_id(entity, attribute)
        if type(row) is not dict or row.get('record_id') != rid:
            raise ValueError('record key mismatch')
        if type(row.get('revision_id')) is not str or not re.fullmatch('[0-9a-f]{32}', row['revision_id']):
            raise ValueError('invalid current revision')
        raw = row['value']
        if type(raw) is not str or len(raw.encode('utf-8')) > 65536:
            raise ValueError('bounded fact JSON required')
        if hashlib.sha256(raw.encode('utf-8')).hexdigest() != row.get('content_sha256'):
            raise ValueError('content hash mismatch')
        value = json.loads(raw, object_pairs_hook=_unique, parse_constant=_constant)
        if (type(value) is not dict or set(value) !=
                {'schema', 'entity_id', 'attribute_id', 'state', 'text'}
                or value['schema'] != 'loci.fact.v1' or value['entity_id'] != entity
                or value['attribute_id'] != attribute):
            raise ValueError('fact envelope mismatch')
        fact_value(entity, attribute, state=value['state'], text=value['text'])
        return value
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise FactRecallDenied('invalid current fact envelope') from exc


def _reference(row):
    return None if row is None else {key: row[key] for key in
                                    ('record_id', 'revision_id', 'content_sha256')}


class ScopedFactRecall:
    """Server-owned dependency injection; disabled until explicitly wired.

    The mandatory local tokenizer counts the EXACT returned context_text; its
    declared reference is metadata, not independent tokenizer verification.
    This budgets only this bundle, not the entire chat template/output reserve.
    No policy/key provisioning, writes, history access, cached values or fallback.
    existing_only=True refuses missing/uninitialized stores using read-only SQLite.
    The default retains the historical store-initialization path for old callers.
    """
    def __init__(self, access, *, count_tokens, tokenizer_ref, max_tokens, max_notes=16, existing_only=False):
        if type(access) is not TenantAccess or not callable(count_tokens) or not _label(tokenizer_ref):
            raise TypeError('TenantAccess and trusted tokenizer with reference required')
        if type(max_tokens) is not int or not 1 <= max_tokens <= 65536:
            raise ValueError('bounded positive token allocation required')
        if type(max_notes) is not int or not 1 <= max_notes <= 16:
            raise ValueError('bounded note allocation required')
        if type(existing_only) is not bool:
            raise ValueError('explicit existing-only mode required')
        self.access, self.count_tokens, self.tokenizer_ref = access, count_tokens, tokenizer_ref
        self.max_tokens, self.max_notes = max_tokens, max_notes
        self.existing_only = existing_only

    def read(self, credential, workspace, scope, entity_id, attributes):
        if (not _label(entity_id) or type(attributes) not in (tuple, list)
                or not 1 <= len(attributes) <= 16 or not all(_label(a) for a in attributes)
                or len(set(attributes)) != len(attributes)):
            raise ValueError('bounded unique exact requested attributes required')
        attributes = tuple(attributes)  # Freeze before any trusted callback.
        max_notes, max_tokens = self.max_notes, self.max_tokens
        count_tokens, tokenizer_ref = self.count_tokens, self.tokenizer_ref
        existing_only = self.existing_only
        try:
            session = self.access.verify(credential)
        except Exception as exc:
            raise FactRecallDenied('verified session unavailable') from exc
        if type(session) is not VerifiedSession:
            raise FactRecallDenied('verified session required')
        binding = (session.issuer, session.subject)

        def verify(token):
            current = self.access.verify(token)
            if type(current) is not VerifiedSession or (current.issuer, current.subject) != binding:
                raise FactRecallDenied('verified subject changed')
            return current

        bound = TenantAccess(self.access.root, verify=verify,
                             policy=self.access.policy, clock=self.access.clock)
        identity = bound.authorized_identity(credential, workspace, scope, 'get')
        references, notes, unavailable = {}, [], []
        for attribute in attributes:
            rid = fact_record_id(entity_id, attribute)
            row = bound.get_record(credential, workspace, scope, rid, expected_identity=identity, existing_only=existing_only)
            value = _decode(row, entity_id, attribute)
            references[attribute] = _reference(row)
            if value is None or value['state'] != 'asserted':
                unavailable.append(attribute)
            else:
                notes.append({'attribute_id': attribute, 'text': value['text'],
                              'citation': references[attribute]})
        complete = not unavailable and len(notes) <= max_notes
        context, used = '', 0
        if complete:
            context = _canonical({'schema': 'loci.fact.bundle.v1',
                                  'entity_id': entity_id, 'facts': notes})
            if len(context.encode('utf-8')) > 196608:
                raise FactRecallDenied('bounded context bytes exceeded')
            try:
                used = count_tokens(context)
            except Exception as exc:
                raise FactRecallDenied('tokenizer unavailable') from exc
            if type(used) is not int or not 0 <= used <= 10000000:
                raise FactRecallDenied('invalid tokenizer result')
            complete = used <= max_tokens
        # Tokenizer runs BEFORE fresh reads. Never return an older claim because
        # its current revision is missing, conflicted, malformed or over budget.
        for attribute in attributes:
            row = bound.get_record(credential, workspace, scope,
                                   fact_record_id(entity_id, attribute), expected_identity=identity, existing_only=existing_only)
            _decode(row, entity_id, attribute)
            if _reference(row) != references[attribute]:
                raise FactRecallDenied('current fact changed during preparation')
        if bound.authorized_identity(credential, workspace, scope, 'get') != identity:
            raise FactRecallDenied('authenticated identity changed')
        return {'complete': complete, 'context_text': context if complete else '',
                'citations': tuple(references[a] for a in attributes) if complete else (),
                'unavailable_attributes': tuple(unavailable),
                'allocation_exceeded': not unavailable and not complete,
                'context_tokens': used if complete else 0,
                'tokenizer_ref': tokenizer_ref, 'max_tokens': max_tokens,
                'truth_attested': False}
