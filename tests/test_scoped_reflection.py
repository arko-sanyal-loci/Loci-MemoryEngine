import copy
from dataclasses import replace
import hashlib
import hmac
import json
from pathlib import Path
import tempfile
import unittest

from loci_engine.tenant_access import TenantAccess, VerifiedSession, AccessPolicy, Grant, AccessDenied
from loci_engine.tenant_storage import IsolationError
from loci_engine.scoped_reflection import (
    ScopedReflection, HMACOutcomeVerifier, ReflectionPermit, EvidenceDenied,
    canonical, digest, record_id,
)


class ScopedReflectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'stores'
        self.now = 100
        self.sessions = {'alice': VerifiedSession('issuer', 'alice-sub', 1000),
                         'bob': VerifiedSession('issuer', 'bob-sub', 1000)}
        self.rules = {}
        for who in ('alice', 'bob'):
            for workspace in ('lab', 'other'):
                self.rules[(who + '-sub', workspace)] = AccessPolicy(
                    'issuer', who + '-sub', who, workspace, True, 1000, False,
                    tuple(Grant(who, workspace, scope, op, 1000)
                          for scope in ('work', 'personal')
                          for op in ('get', 'put', 'history', 'reflect')))
        self.access = TenantAccess(self.root, verify=lambda token: self.sessions[token],
                                   policy=lambda issuer, sub, w: self.rules[(sub, w)],
                                   clock=lambda: self.now)
        self.key = b'synthetic-test-runner-key-32bytes!'
        self.key_calls = []

        def key_lookup(signer, identity):
            self.key_calls.append((signer, identity))
            return self.key if signer == 'runner-one' else None

        self.verifier = HMACOutcomeVerifier(key_lookup, clock=lambda: self.now)
        self.permit_override = None
        self.permit_calls = []

        def permit(identity, rid, revision, receipt_sha):
            self.permit_calls.append((identity, rid, revision, receipt_sha))
            if self.permit_override is not None:
                return self.permit_override
            return ReflectionPermit(identity.principal, identity.workspace, identity.scope,
                                    'issuer', identity.principal + '-sub', rid, revision,
                                    receipt_sha, 'review-fixture', 'consent-fixture', 500)

        self.permit = permit
        self.adapter = ScopedReflection(self.access, verify_outcome=self.verifier,
                                        authorize_outcome=permit)
        self.reflection = {
            'goal_id': 'goal-one', 'task_id': 'task-one', 'step_type': 'auth',
            'attempt_id': 'attempt-one', 'contract_sha256': 'a' * 64,
            'artifact_sha256': 'b' * 64, 'suite_sha256': 'c' * 64,
            'what_did': 'Synthetic change', 'how_better': 'Check the boundary',
            'lesson': 'A synthetic candidate, not ground truth',
        }

    def create(self, token='alice', workspace='lab', scope='work', reflection=None):
        return self.adapter.record(token, workspace, scope,
                                   self.reflection if reflection is None else reflection)

    def sign(self, payload, key=None, domain=None):
        raw = (HMACOutcomeVerifier.DOMAIN if domain is None else domain) + canonical(payload).encode()
        return {'payload': payload, 'signature': hmac.new(
            self.key if key is None else key, raw, hashlib.sha256).hexdigest()}

    def receipt(self, entry, token='alice', workspace='lab', scope='work'):
        row = self.access.get_record(token, workspace, scope, entry['record_id'])
        data = json.loads(row['value'])
        ref = data['reflection']
        binding = data['binding'] | {
            'record_id': entry['record_id'], 'revision_id': row['revision_id'],
            'content_sha256': row['content_sha256'], 'lesson_sha256': digest(ref['lesson']),
            **{k: ref[k] for k in ('goal_id', 'task_id', 'step_type', 'attempt_id',
                                   'contract_sha256', 'artifact_sha256', 'suite_sha256')},
        }
        return self.sign({'format': 'arc.reflection.outcome.v1', 'signer': 'runner-one',
                          'receipt_id': 'external-run-one', 'binding': binding,
                          'issued_at': 90, 'expires_at': 400,
                          'evidence_sha256': 'e' * 64, 'total': 3, 'passed': 3,
                          'failed': 0, 'skipped': 0, 'errors': 0})

    def attach(self, entry, receipt, **kwargs):
        return self.adapter.attach_outcome('alice', 'lab', 'work', entry['record_id'],
                                           expected_parent=entry['revision_id'],
                                           receipt=receipt, **kwargs)

    def history(self, entry):
        return self.access.history('alice', 'lab', 'work', entry['record_id'])

    def test_candidate_and_attestation_are_one_revision_not_facts(self):
        entry = self.create()
        receipt = self.receipt(entry)
        attached = self.attach(entry, receipt)
        self.assertNotEqual(entry['revision_id'], attached['revision_id'])
        self.assertEqual(attached['epistemic_status'], 'candidate')
        self.assertFalse(attached['production_admission'])
        history = self.history(entry)
        self.assertEqual(len(history), 2)
        self.assertIsNone(json.loads(history[0]['value'])['outcome'])
        current = self.adapter.read('alice', 'lab', 'work', entry['record_id'])
        self.assertTrue(current['historical_evidence_only'])
        self.assertEqual(current['candidate']['outcome']['receipt'], receipt)
        self.assertEqual(current['candidate']['epistemic_status'], 'candidate')
        self.assertEqual({h['provenance'] for h in history}, {'application'})

    def test_same_key_separates_users_workspaces_and_personal(self):
        a = self.create()
        other = self.create('bob')
        personal = self.create(scope='personal')
        workspace = self.create(workspace='other')
        self.assertEqual(len({x['record_id'] for x in (a, other, personal, workspace)}), 1)
        self.assertEqual(len({x['revision_id'] for x in (a, other, personal, workspace)}), 4)
        for token, w, scope, principal in (('alice', 'lab', 'work', 'alice'),
                                           ('bob', 'lab', 'work', 'bob'),
                                           ('alice', 'other', 'work', 'alice'),
                                           ('alice', 'lab', 'personal', 'alice')):
            r = self.adapter.read(token, w, scope, a['record_id'])
            self.assertEqual(r['candidate']['binding'], {
                'principal': principal, 'workspace': w, 'scope': scope,
                'issuer': 'issuer', 'subject': principal + '-sub'})

    def test_exact_goal_task_step_attempt_no_hot_cache(self):
        original = self.create()
        for name in ('goal_id', 'task_id', 'step_type', 'attempt_id'):
            with self.subTest(name=name):
                ref = self.reflection | {name: 'different'}
                entry = self.create(reflection=ref)
                self.assertNotEqual(entry['record_id'], original['record_id'])
                self.assertIsNone(self.adapter.read('bob', 'lab', 'work', entry['record_id']))

    def test_no_owner_field_or_invalid_reflection(self):
        for change in ({'owner': 'bob'}, {'goal_id': ''}, {'attempt_id': '../\n'},
                       {'suite_sha256': 'not-a-hash'}, {'lesson': ''}, {'lesson': 'x' * 8193}):
            with self.subTest(change=list(change)):
                with self.assertRaises(ValueError):
                    self.create(reflection=self.reflection | change)
        self.assertFalse(self.root.exists())

    def test_corrections_require_explicit_parent_and_preserve_history(self):
        entry = self.create()
        changed = self.reflection | {'lesson': 'A corrected candidate'}
        with self.assertRaises(IsolationError):
            self.create(reflection=changed)
        newer = self.adapter.record('alice', 'lab', 'work', changed,
                                    expected_parent=entry['revision_id'])
        self.assertEqual(newer['record_id'], entry['record_id'])
        self.assertEqual(len(self.history(entry)), 2)

    def test_required_reflect_put_and_get_grants(self):
        original = self.rules[('alice-sub', 'lab')]
        for op in ('reflect', 'put'):
            self.rules[('alice-sub', 'lab')] = replace(original, grants=tuple(
                g for g in original.grants if g.operation != op))
            with self.subTest(op=op), self.assertRaises(AccessDenied):
                self.create()
        self.assertFalse(self.root.exists())
        self.rules[('alice-sub', 'lab')] = original
        entry = self.create()
        for op in ('reflect', 'get'):
            self.rules[('alice-sub', 'lab')] = replace(original, grants=tuple(
                g for g in original.grants if g.operation != op))
            with self.subTest(op=op), self.assertRaises(AccessDenied):
                self.adapter.read('alice', 'lab', 'work', entry['record_id'])

    def test_personal_requires_separate_grants_no_admin_shortcut(self):
        rule = self.rules[('alice-sub', 'lab')]
        self.rules[('alice-sub', 'lab')] = replace(rule, grants=tuple(
            g for g in rule.grants if g.scope == 'work'))
        with self.assertRaises(AccessDenied):
            self.create(scope='personal')
        self.assertFalse(self.root.exists())

    def test_correction_cannot_rebind_old_subject_to_alias(self):
        entry = self.create()
        self.sessions['alice'] = VerifiedSession('issuer', 'alias-sub', 1000)
        self.rules[('alias-sub', 'lab')] = replace(
            self.rules[('alice-sub', 'lab')], subject='alias-sub')
        with self.assertRaises(AccessDenied):
            self.adapter.record('alice', 'lab', 'work', self.reflection | {'lesson': 'changed'},
                                 expected_parent=entry['revision_id'])
        self.sessions['alice'] = VerifiedSession('issuer', 'alice-sub', 1000)
        self.assertEqual(len(self.history(entry)), 1)

    def test_reflect_expiry_is_checked_after_operation_policy_lookup(self):
        entry = self.create()
        original = self.access.policy

        def slow(*args):
            rule = original(*args)
            self.now = 150
            return replace(rule, grants=tuple(replace(g, expires_at=140)
                           if g.operation == 'reflect' else g for g in rule.grants))

        self.access.policy = slow
        with self.assertRaises(AccessDenied):
            self.adapter.read('alice', 'lab', 'work', entry['record_id'])

    def test_revoked_reflect_in_final_operation_snapshot_denies_write(self):
        entry = self.create()
        receipt = self.receipt(entry)
        original = self.access.policy
        final_write = [False]

        def permit(*args):
            value = self.permit(*args)
            final_write[0] = len(self.permit_calls) == 2
            return value

        def policy(*args):
            value = original(*args)
            if final_write[0]:
                return replace(value, grants=tuple(g for g in value.grants if g.operation != 'reflect'))
            return value

        self.access.policy = policy
        self.adapter.authorize_outcome = permit
        with self.assertRaises(AccessDenied):
            self.attach(entry, receipt)
        self.access.policy = original
        self.assertEqual(len(self.history(entry)), 1)

    def test_valid_signature_cannot_target_another_binding(self):
        entry = self.create()
        receipt = self.receipt(entry)
        for field in receipt['payload']['binding']:
            with self.subTest(field=field):
                payload = copy.deepcopy(receipt['payload'])
                payload['binding'][field] = 'wrong'
                with self.assertRaises(EvidenceDenied):
                    self.attach(entry, self.sign(payload))
        self.assertEqual(len(self.history(entry)), 1)

    def test_wrong_key_domain_signature_and_tampering(self):
        entry = self.create()
        receipt = self.receipt(entry)
        candidates = [self.sign(receipt['payload'], key=b'wrong' * 8),
                      self.sign(receipt['payload'], domain=b'other-purpose'),
                      receipt | {'signature': '0' * 64},
                      {'payload': receipt['payload'] | {'passed': 2}, 'signature': receipt['signature']}]
        for envelope in candidates:
            with self.subTest(envelope=envelope['signature']), self.assertRaises(EvidenceDenied):
                self.attach(entry, envelope)
        self.assertEqual(len(self.history(entry)), 1)

    def test_invalid_counts_and_dates_fail_closed(self):
        entry = self.create()
        receipt = self.receipt(entry)
        for changes in ({'passed': True}, {'total': -1}, {'total': 4},
                        {'issued_at': 101}, {'expires_at': 100}, {'expires_at': 5000},
                        {'issued_at': True}, {'skipped': -1}, {'evidence_sha256': 'bad'}):
            with self.subTest(changes=changes), self.assertRaises(EvidenceDenied):
                self.attach(entry, self.sign(receipt['payload'] | changes))
        self.assertEqual(len(self.history(entry)), 1)

    def test_zero_skipped_failed_outcomes_remain_candidates(self):
        for counts in ({'total': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': 0},
                       {'total': 3, 'passed': 1, 'failed': 1, 'skipped': 1, 'errors': 0},
                       {'total': 3, 'passed': 0, 'failed': 0, 'skipped': 0, 'errors': 3}):
            ref = self.reflection | {'attempt_id': str(counts)}
            entry = self.create(reflection=ref)
            receipt = self.receipt(entry)
            result = self.attach(entry, self.sign(receipt['payload'] | counts))
            self.assertEqual(result['epistemic_status'], 'candidate')
            self.assertFalse(result['production_admission'])

    def test_missing_expired_revoked_or_wrong_permit(self):
        entry = self.create()
        receipt = self.receipt(entry)
        identity = self.access.authorized_identity('alice', 'lab', 'work', 'reflect')
        permit = self.permit(identity, entry['record_id'], entry['revision_id'], digest(receipt))
        for change in ({'principal': 'bob'}, {'scope': 'personal'}, {'issuer': 'elsewhere'},
                       {'subject': 'different'}, {'workspace': 'other'}, {'revision_id': 'wrong'},
                       {'record_id': 'wrong'}, {'receipt_sha256': '0' * 64},
                       {'reviewer_ref': ''}, {'consent_ref': ''}, {'revoked': True},
                       {'expires_at': 100}, {'expires_at': True}):
            self.permit_override = replace(permit, **change)
            with self.subTest(change=change), self.assertRaises(EvidenceDenied):
                self.attach(entry, receipt)
        self.adapter.authorize_outcome = lambda *args: None
        with self.assertRaises(EvidenceDenied):
            self.attach(entry, receipt)
        self.assertEqual(len(self.history(entry)), 1)

    def test_revocation_during_external_callback_denies_append(self):
        entry = self.create()
        receipt = self.receipt(entry)
        original = self.rules[('alice-sub', 'lab')]

        def revoke(*args):
            p = self.permit(*args)
            self.rules[('alice-sub', 'lab')] = replace(original, revoked=True)
            return p

        self.adapter.authorize_outcome = revoke
        with self.assertRaises(AccessDenied):
            self.attach(entry, receipt)
        self.rules[('alice-sub', 'lab')] = original
        self.assertEqual(len(self.history(entry)), 1)

    def test_key_revocation_during_external_callback_denies_append(self):
        entry = self.create()
        receipt = self.receipt(entry)

        def revoke(*args):
            p = self.permit(*args)
            self.key = None
            return p

        self.adapter.authorize_outcome = revoke
        with self.assertRaises(EvidenceDenied):
            self.attach(entry, receipt)
        self.assertEqual(len(self.history(entry)), 1)

    def test_exact_permit_revoked_by_second_key_lookup_denies_append(self):
        entry = self.create()
        receipt = self.receipt(entry)
        original = self.verifier.key_lookup
        revoked = [False]
        calls = [0]

        def keys(*args):
            calls[0] += 1
            if calls[0] == 2:
                revoked[0] = True
            return original(*args)

        def permit(*args):
            value = self.permit(*args)
            return replace(value, revoked=revoked[0])

        self.verifier.key_lookup = keys
        self.adapter.authorize_outcome = permit
        with self.assertRaises(EvidenceDenied):
            self.attach(entry, receipt)
        self.assertTrue(revoked[0])
        self.assertEqual(len(self.history(entry)), 1)

    def test_fresh_permit_is_revalidated_not_only_equal(self):
        entry = self.create()
        receipt = self.receipt(entry)
        calls = [0]

        def permit(*args):
            value = self.permit(*args)
            calls[0] += 1
            return replace(value, revoked=0) if calls[0] == 2 else value

        self.adapter.authorize_outcome = permit
        with self.assertRaises(EvidenceDenied):
            self.attach(entry, receipt)
        self.assertEqual(calls[0], 2)
        self.assertEqual(len(self.history(entry)), 1)

    def test_second_verifier_must_return_identical_canonical_payload(self):
        entry = self.create()
        receipt = self.receipt(entry)
        calls = [0]

        def changed(envelope, identity):
            payload = self.verifier(envelope, identity)
            calls[0] += 1
            if calls[0] == 2:
                payload['errors'] = False  # Python False == 0, JSON types differ.
            return payload

        self.adapter.verify_outcome = changed
        with self.assertRaises(EvidenceDenied):
            self.attach(entry, receipt)
        self.assertEqual(len(self.history(entry)), 1)

    def test_subject_remap_to_same_principal_during_callback_denied(self):
        entry = self.create()
        receipt = self.receipt(entry)

        def remap(*args):
            p = self.permit(*args)
            self.sessions['alice'] = VerifiedSession('issuer', 'alias-sub', 1000)
            self.rules[('alias-sub', 'lab')] = replace(
                self.rules[('alice-sub', 'lab')], subject='alias-sub')
            return p

        self.adapter.authorize_outcome = remap
        with self.assertRaises(AccessDenied):
            self.attach(entry, receipt)
        self.sessions['alice'] = VerifiedSession('issuer', 'alice-sub', 1000)
        self.assertEqual(len(self.history(entry)), 1)

    def test_expiry_inside_final_put_policy_lookup_denied(self):
        entry = self.create()
        receipt = self.receipt(entry)
        original = self.access.policy
        armed = [False]

        def policy(*args):
            result = original(*args)
            if armed[0]:
                # Final put is the second lookup after final reflect admission.
                armed[0] -= 1
                if not armed[0]:
                    self.now = 401
            return result

        def permit(*args):
            result = self.permit(*args)
            # Arm only the final permit lookup, immediately before put.
            armed[0] = 1 if len(self.permit_calls) == 2 else 0
            return result

        self.access.policy = policy
        self.adapter.authorize_outcome = permit
        with self.assertRaises(AccessDenied):
            self.attach(entry, receipt)
        self.now = 100
        self.assertEqual(len(self.history(entry)), 1)

    def test_replay_and_stale_candidate_receipt_denied(self):
        entry = self.create()
        receipt = self.receipt(entry)
        attached = self.attach(entry, receipt)
        for previous in (entry, attached):
            with self.subTest(revision=previous['revision_id']), self.assertRaises(EvidenceDenied):
                self.attach(previous, receipt)
        self.assertEqual(len(self.history(entry)), 2)

    def test_concurrent_correction_blocks_outcome_cas(self):
        entry = self.create()
        receipt = self.receipt(entry)

        def edit(*args):
            p = self.permit(*args)
            if len(self.permit_calls) == 1:
                self.adapter.record('alice', 'lab', 'work', self.reflection | {'lesson': 'Changed'},
                                     expected_parent=entry['revision_id'])
            return p

        self.adapter.authorize_outcome = edit
        with self.assertRaises(IsolationError):
            self.attach(entry, receipt)
        self.assertEqual(len(self.history(entry)), 2)
        self.assertIsNone(json.loads(self.history(entry)[-1]['value'])['outcome'])

    def test_mutating_request_during_callback_cannot_substitute_receipt(self):
        entry = self.create()
        receipt = self.receipt(entry)
        frozen = copy.deepcopy(receipt)

        def mutate(*args):
            p = self.permit(*args)
            receipt['payload']['binding']['principal'] = 'bob'
            return p

        self.adapter.authorize_outcome = mutate
        self.attach(entry, receipt)
        data = json.loads(self.history(entry)[-1]['value'])
        self.assertEqual(data['outcome']['receipt'], frozen)

    def test_missing_current_record_and_bad_id(self):
        rid = record_id(self.reflection)
        self.assertIsNone(self.adapter.read('alice', 'lab', 'work', rid))
        with self.assertRaises(EvidenceDenied):
            self.adapter.attach_outcome('alice', 'lab', 'work', rid,
                                         expected_parent='0' * 32, receipt={})
        for rid in ('arbitrary', '../secret', None):
            with self.subTest(rid=rid), self.assertRaises(ValueError):
                self.adapter.read('alice', 'lab', 'work', rid)


if __name__ == '__main__':
    unittest.main()
