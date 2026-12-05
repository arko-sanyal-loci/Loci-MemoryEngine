"""Public synthetic broker diagnostics; all provider requests are mocked."""
from concurrent.futures import Future, ThreadPoolExecutor
import threading
import unittest
from unittest.mock import Mock, patch

import requests
from loci_engine.broker import (
    Broker, Job, JobStatus, Blueprint, UnscopedMemoryError, UnknownCompletionError, _Slot,
)


class ImmediateExecutor:
    def submit(self, fn, *args):
        future = Future()
        try:
            future.set_result(fn(*args))
        except BaseException as exc:
            future.set_exception(exc)
        return future

    def shutdown(self, **kwargs):
        pass


class BrokerGuardTests(unittest.TestCase):
    def setUp(self):
        self.http = patch('loci_engine.broker.requests.post',
                          side_effect=AssertionError('unplanned provider call'))
        self.post = self.http.start()
        self.addCleanup(self.http.stop)

    def make(self, **kwargs):
        values = dict(vram_gb_total=16, model='public-fixture:1', max_slots=2,
                      model_vram_gb=1, staging_gb=0.1)
        values.update(kwargs)
        broker = Broker(**values)
        self.addCleanup(broker.shutdown)
        return broker

    def response(self, **changes):
        response = Mock()
        response.json.return_value = dict(response='synthetic', model='public-fixture:1',
                                          done=True, done_reason='stop') | changes
        return response

    def immediate(self, broker):
        broker._executor.shutdown()
        broker._executor = ImmediateExecutor()

    def test_construction_no_model_calls_or_ambient_reads(self):
        broker = self.make()
        with self.assertRaises(UnscopedMemoryError):
            broker.stage_memories('auth')
        self.post.assert_not_called()

    def test_ambient_source_rejected_before_pool_allocation(self):
        engine = Mock()
        for engine in (engine, False, {}, ''):
            with self.subTest(engine=type(engine).__name__), patch(
                    'loci_engine.broker.ThreadPoolExecutor') as pool:
                with self.assertRaises(UnscopedMemoryError):
                    Broker(loci_engine=engine, vram_gb_total=16)
                pool.assert_not_called()
        self.post.assert_not_called()

    def test_source_attached_later_cannot_skip_guard_with_context(self):
        broker = self.make()
        engine = Mock()
        broker.loci = engine
        with self.assertRaises(UnscopedMemoryError):
            broker.stage_memories('auth')
        with self.assertRaises(UnscopedMemoryError):
            broker.submit(Job('auth', 'public', context='provided'))
        engine.recall.assert_not_called()
        self.post.assert_not_called()

    def test_explicit_finite_per_device_budget_and_config(self):
        for kwargs in ({}, {'vram_gb_total': True}, {'vram_gb_total': 0},
                       {'vram_gb_total': float('nan')}, {'vram_gb_total': float('inf')},
                       {'vram_gb_total': 16, 'max_slots': True},
                       {'vram_gb_total': 16, 'model_vram_gb': float('nan')},
                       {'vram_gb_total': 16, 'kv_cache_gb': 0},
                       {'vram_gb_total': 16, 'staging_gb': -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Broker(**kwargs)
        self.post.assert_not_called()

    def test_mixed_model_weights_cannot_share_single_budget(self):
        with self.assertRaises(ValueError):
            self.make(tier_models={'large': 'different:32b'})
        broker = self.make()
        broker.tier_models['medium'] = 'changed:32b'
        with self.assertRaises(ValueError):
            broker.submit(Job('auth', 'public'))
        self.post.assert_not_called()

    def test_instant_worker_completion_is_not_overwritten(self):
        broker = self.make()
        self.immediate(broker)
        self.post.side_effect = None
        self.post.return_value = self.response()
        job = Job('auth', 'public')
        broker.submit(job)
        self.assertEqual(broker.result(job.id, timeout=0), 'synthetic')
        self.assertEqual(broker._slots[job.id].status, JobStatus.DONE)
        self.assertEqual(broker.stats()['reserved_slots'], 0)

    def test_duplicate_job_id_never_replays_provider_call(self):
        broker = self.make()
        self.immediate(broker)
        self.post.side_effect = None
        self.post.return_value = self.response()
        job = Job('auth', 'public')
        broker.submit(job)
        with self.assertRaises(ValueError):
            broker.submit(job)
        self.assertEqual(self.post.call_count, 1)

    def test_parallel_reservations_are_atomic(self):
        broker = self.make(max_slots=1)
        barrier = threading.Barrier(8)

        def reserve(i):
            slot = _Slot(str(i), JobStatus.PENDING, None, grade=1, kv_budget=1)
            barrier.wait(timeout=2)
            return broker._reserve_slot(slot)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(reserve, range(8)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(broker.stats()['reserved_slots'], 1)
        self.post.assert_not_called()

    def test_existing_high_grade_reservation_keeps_dedicated_cap(self):
        broker = self.make(max_slots=4)
        high = _Slot('high', JobStatus.PENDING, None, grade=10, kv_budget=1)
        low = _Slot('low', JobStatus.PENDING, None, grade=1, kv_budget=1)
        self.assertTrue(broker._reserve_slot(high))
        self.assertFalse(broker._reserve_slot(low))
        high.status = JobStatus.DONE
        high.reserved = False
        self.assertTrue(broker._reserve_slot(low))

    def test_cancel_before_future_publication_retains_active_post_reservation(self):
        broker = self.make(max_slots=1)
        entered, release, publish = threading.Event(), threading.Event(), threading.Event()
        self.addCleanup(release.set)
        self.addCleanup(publish.set)
        original = broker._executor

        class DelayedPublication:
            def submit(self, fn, *args):
                future = original.submit(fn, *args)
                if not publish.wait(2):
                    raise AssertionError('fixture publication timeout')
                return future

            def shutdown(self, **kwargs):
                original.shutdown(**kwargs)

        def provider(*args, **kwargs):
            entered.set()
            if not release.wait(2):
                raise AssertionError('fixture provider timeout')
            return self.response()

        broker._executor = DelayedPublication()
        self.post.side_effect = provider
        job = Job('auth', 'public')
        errors = []

        def submit():
            try:
                broker.submit(job)
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=submit, daemon=True)
        thread.start()
        self.assertTrue(entered.wait(1))
        self.assertIsNone(broker._slots[job.id].future)
        self.assertTrue(broker.cancel(job.id))
        self.assertFalse(broker._has_spare_slot())
        self.assertEqual(broker.stats()['reserved_slots'], 1)
        publish.set()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        release.set()
        broker._slots[job.id].future.result(timeout=1)
        self.assertEqual(broker.stats()['reserved_slots'], 0)

    def test_current_contract_is_graded_instead_of_reusing_history(self):
        broker = self.make()
        broker._grader.predict = Mock(return_value=1)
        broker._grader.grade_contract = Mock(return_value=9)
        grade, tier, _ = broker._grade_job(Job('same-type', 'public', contract='new contract'))
        self.assertEqual((grade, tier), (9, 'large'))
        broker._grader.grade_contract.assert_called_once_with('new contract', 'same-type')

    def test_unsatisfiable_job_and_invalid_timeout_do_not_wait_or_dispatch(self):
        broker = self.make(vram_gb_total=1)
        with self.assertRaises(ValueError):
            broker.submit(Job('auth', 'public'))
        for value in (0, -1, True, float('nan')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                broker.submit(Job('auth', 'public', timeout=value))
        self.post.assert_not_called()

    def test_admission_timeout_and_cancelled_inflight_retains_capacity(self):
        broker = self.make(max_slots=1)
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def provider(*args, **kwargs):
            started.set()
            if not release.wait(2):
                raise AssertionError('fixture release timeout')
            return self.response()

        self.post.side_effect = provider
        job = Job('auth', 'public')
        broker.submit(job)
        self.assertTrue(started.wait(1))
        self.assertTrue(broker.cancel(job.id))
        self.assertEqual(broker.stats()['reserved_slots'], 1)
        with self.assertRaises(TimeoutError):
            broker.submit(Job('auth', 'other', timeout=0.02))
        self.assertEqual(self.post.call_count, 1)
        release.set()
        broker._slots[job.id].future.result(timeout=1)
        self.assertIsNone(broker.result(job.id, timeout=0))
        self.assertEqual(broker.stats()['reserved_slots'], 0)

    def test_cancel_while_json_parses_does_not_deliver_result_or_callback(self):
        broker = self.make()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        response = self.response()

        def slow_json():
            entered.set()
            if not release.wait(2):
                raise AssertionError('fixture release timeout')
            return dict(response='synthetic', model='public-fixture:1', done=True, done_reason='stop')

        response.json.side_effect = slow_json
        self.post.side_effect = None
        self.post.return_value = response
        callback = Mock()
        job = Job('auth', 'public', callback=callback)
        broker.submit(job)
        self.assertTrue(entered.wait(1))
        self.assertTrue(broker.cancel(job.id))
        release.set()
        broker._slots[job.id].future.result(timeout=1)
        self.assertIsNone(broker.result(job.id, timeout=0))
        callback.assert_not_called()
        self.assertEqual(broker._slots[job.id].status, JobStatus.CANCELLED)

    def test_transport_timeout_quarantines_and_never_retries(self):
        broker = self.make(max_slots=1)
        self.immediate(broker)
        self.post.side_effect = requests.ReadTimeout('synthetic')
        job = Job('auth', 'public')
        broker.submit(job)
        with self.assertRaises(UnknownCompletionError):
            broker.result(job.id, timeout=0)
        self.assertEqual(broker._slots[job.id].status, JobStatus.UNKNOWN)
        self.assertEqual(broker.stats()['reserved_slots'], 1)
        with self.assertRaises(TimeoutError):
            broker.submit(Job('auth', 'other', timeout=0.01))
        self.assertEqual(self.post.call_count, 1)
        self.assertFalse(broker.cancel(job.id))

    def test_incomplete_wrong_model_truncated_and_malformed_responses_quarantine(self):
        for changes in ({'done': False}, {'model': 'different:1'}, {'truncated': True},
                        {'response': None}, {'done_reason': 'length'}, {'done_reason': None}):
            broker = self.make()
            self.immediate(broker)
            self.post.side_effect = None
            self.post.return_value = self.response(**changes)
            job = Job('auth', 'public')
            broker.submit(job)
            with self.subTest(changes=changes):
                self.assertEqual(broker._slots[job.id].status, JobStatus.UNKNOWN)
                with self.assertRaises(UnknownCompletionError):
                    broker.result(job.id, timeout=0)

    def test_disabled_speculation_never_calls_prompt_or_provider(self):
        broker = self.make()
        prompt = Mock()
        with self.assertRaises(RuntimeError):
            broker.speculative_dispatch(Blueprint(), 'current', prompt)
        prompt.assert_not_called()
        self.post.assert_not_called()

    def test_executor_failure_quarantines_submission(self):
        broker = self.make()
        with patch.object(broker._executor, 'submit', side_effect=RuntimeError('synthetic')):
            job = Job('auth', 'public')
            with self.assertRaises(RuntimeError):
                broker.submit(job)
        self.assertEqual(broker._slots[job.id].status, JobStatus.UNKNOWN)
        self.post.assert_not_called()


if __name__ == '__main__':
    unittest.main()
