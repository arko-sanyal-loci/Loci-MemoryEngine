"""Reproduce base PR review failures without models or private stores."""
import importlib.util
from pathlib import Path
import sys
import threading
from unittest.mock import Mock, patch

from loci_engine.broker import Broker, Job
from loci_engine.vectors import VectorStore
from rag.journal import RagAppendixJournal


def test_delayed_consent_transitions_allocate_new_epochs(tmp_path):
    path = str(tmp_path / 'journal.sqlite')
    first = RagAppendixJournal(path)
    second = RagAppendixJournal(path)
    try:
        original = first._append

        def interleave(*args, **kwargs):
            second.grant_consent('user')
            second.revoke_consent('user')
            return original(*args, **kwargs)

        with patch.object(first, '_append', side_effect=interleave):
            first.grant_consent('user')
        assert first.consent_status()['user']['consent_version'] == 2
        for _ in range(3):
            first.append_features('user', {'routine': 'old'}, source='synthetic')
        first.build_profile('user')

        def revoke_interleave(*args, **kwargs):
            second.revoke_consent('user')
            second.grant_consent('user')
            return original(*args, **kwargs)

        with patch.object(first, '_append', side_effect=revoke_interleave):
            first.revoke_consent('user')
        assert first.consent_status()['user'] == {'granted': False, 'consent_version': 3}
        first.grant_consent('user')
        assert first.consent_status()['user']['consent_version'] == 4
        assert first.get_profile('user') is None
        assert first.verify_chain()['valid']
    finally:
        first.close()
        second.close()


def test_concurrent_retrieval_does_not_upgrade_a_stale_wal_snapshot(tmp_path):
    path = str(tmp_path / 'vectors.sqlite')
    store = VectorStore(path, 3)
    store.add(['fixture'], [[1., 0., 0.]], ['text'], [{'source': 'synthetic'}])
    store.close()
    first_read = threading.Event()
    contender_started = threading.Event()
    contender_done = threading.Event()
    errors = []
    results = []
    ready = threading.Barrier(2)

    def query(first):
        s = VectorStore(path, 3)
        try:
            ready.wait(2)
            if first:
                original = s._check_index_manifest

                def pause_after_read():
                    original()
                    first_read.set()
                    assert contender_started.wait(2)
                    # With a deferred transaction, the contender can commit here.
                    # A reserved writer instead blocks it until this query commits.
                    contender_done.wait(0.15)
                s._check_index_manifest = pause_after_read
            else:
                assert first_read.wait(2)
                contender_started.set()
            results.append(s.query([1., 0., 0.]))
        except Exception as exc:
            errors.append(exc)
        finally:
            s.close()
            if not first:
                contender_done.set()

    workers = [threading.Thread(target=query, args=(first,)) for first in (True, False)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(5)
        assert not worker.is_alive()
    assert not errors, errors
    assert len(results) == 2
    assert all(rows[0]['id'] == 'fixture' for rows in results)


def test_completed_provider_callback_can_enqueue_followup():
    broker = Broker(model='fixture', max_slots=1, vram_gb_total=16,
                    model_vram_gb=1, staging_gb=0.1)
    response = Mock()
    response.json.return_value = {'response': 'answer', 'model': 'fixture',
                                  'done': True, 'done_reason': 'stop'}
    callback_done = threading.Event()
    callback_errors = []
    followup = []

    def callback(*_):
        try:
            followup.append(broker.submit(Job(step_type='fixture', prompt='next', timeout=1)))
        except Exception as exc:
            callback_errors.append(exc)
        finally:
            callback_done.set()

    try:
        with patch('loci_engine.broker.requests.post', return_value=response) as post:
            broker.submit(Job(step_type='fixture', prompt='first', callback=callback, timeout=1))
            assert callback_done.wait(3)
            assert not callback_errors, callback_errors
            assert broker.result(followup[0], timeout=3) == 'answer'
            assert post.call_count == 2
    finally:
        broker.shutdown()


def test_temporal_depth_above_seed_limit_retains_requested_results():
    from rag import pipeline
    rows = [{'id': str(i), 'text': 'synthetic', 'distance': 0.1, 'heat': 0.5,
             'metadata': {'source': 'fixture', 'creationdate': str(i)}} for i in range(65)]
    store = Mock()
    store.query.return_value = rows
    store.neighbors.return_value = []
    with patch.object(pipeline, 'VectorStore', return_value=store), \
            patch.object(pipeline, 'embed', return_value=[[1., 0., 0.]]), \
            patch.object(pipeline, 'generate', return_value='answer'), \
            patch.object(pipeline.config, 'COMPRESS_RATIO', 0):
        result = pipeline.query('What is the history of this feature?', top_k=65)
    assert result['recall_depth'] == 65
    assert result['seed_count'] == 65
    assert result['context_count'] == 65
    assert len(store.neighbors.call_args.args[0]) == 64
    assert result['answer'] == 'answer'


def test_independent_benchmark_sessions_preserve_weights_not_history(tmp_path):
    spec = importlib.util.spec_from_file_location('consolidation_fear',
        Path(__file__).parents[1] / 'research/fear_and_absence/fear_and_absence_harness.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    detector = module.DetectorEngine(alpha=0.8, use_embeddings=False)
    session = module.generate_session('checked_out', seed=13)
    now = max(u.t for u in session)
    cases = [{'id': 'fixture', 'utterances': session, 'true_label': 'checked_out'}]
    fresh = module.run_blind_validation(detector, cases, verbose=False)['predictions'][0]
    for archetype in ('cooperator', 'defector'):
        detector.detect('user', module.generate_session(archetype, seed=99), now)
    original_scores = {k: list(v) for k, v in detector._scores.items()}
    repeated = module.run_blind_validation(detector, cases, verbose=False)['predictions'][0]
    assert (fresh['ai'], fresh['predicted']) == (repeated['ai'], repeated['predicted'])
    assert detector._scores == original_scores
    destination = tmp_path / 'nested' / 'predictions.json'
    module.run_blind_validation(detector, [{'id': 'fixture', 'utterances': session,
        'true_label': 'checked_out'}], output_path=str(destination), verbose=False)
    assert destination.is_file()
    import pytest
    with pytest.raises(FileExistsError):
        module.run_blind_validation(detector, [{'utterances': session}],
                                   output_path=str(destination), verbose=False)
