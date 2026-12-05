"""Legacy numeric admission and fail-closed RPC regression tests; no live service."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import pytest

from loci_engine import goodwill
from loci_engine.unified_core import NonOffsettingGoodwillLedger


@pytest.mark.parametrize('field,value', [
    ('delta', float('nan')), ('delta', float('inf')), ('delta', True),
    ('delta', '1'), ('delta', 10**1000),
    ('current_day', float('nan')), ('current_day', float('-inf')),
    ('current_day', False), ('weight', -1), ('weight', float('nan')),
    ('weight', float('inf')), ('weight', True), ('is_formative', 'false'),
    ('is_formative', 1),
])
def test_invalid_evidence_does_not_mutate_ledger_or_register_method(field, value, monkeypatch):
    monkeypatch.setattr(goodwill, '_REGISTRY', {})
    args = dict(delta=1.0, current_day=0.0, weight=1.0, is_formative=False)
    args[field] = value
    ledger = NonOffsettingGoodwillLedger()
    ledger.record_goodwill(0.5, 0)
    before = ledger.compute_active_v_good(0)
    with pytest.raises(ValueError):
        ledger.record_goodwill(**args)
    assert ledger.compute_active_v_good(0) == before
    with pytest.raises(ValueError):
        goodwill.record_helped_outcome('new-method', **args)
    assert goodwill.list_known_methods() == []


def test_overflow_is_rejected_before_formative_accumulation_changes():
    ledger = NonOffsettingGoodwillLedger()
    with pytest.raises(ValueError):
        ledger.record_goodwill(1e308, 0, weight=2)
    assert ledger.compute_active_v_good(0) == 0
    ledger.record_goodwill(1e308, 0, is_formative=True)
    with pytest.raises(ValueError):
        ledger.record_goodwill(1e308, 0, is_formative=True)
    assert ledger._total_formative_goodwill == 1e308
    assert math.isfinite(ledger.compute_active_v_good(0))


def test_finite_nonpositive_legacy_events_remain_noops_and_decay_is_unchanged():
    ledger = NonOffsettingGoodwillLedger()
    ledger.record_goodwill(-1, 0)
    ledger.record_goodwill(0, 0)
    assert ledger.compute_active_v_good(0) == 0
    ledger.record_goodwill(1, 0, weight=0.5)
    assert ledger.compute_active_v_good(45) == pytest.approx(math.tanh(0.25))
    decision = ledger.assert_non_offsetting_clearance(-1, ledger.compute_active_v_good(0), 0.1)
    assert decision['execution_permitted'] is False
    assert decision['bypassed_by_goodwill'] is False


@pytest.mark.parametrize('day', [float('nan'), float('inf'), True])
def test_invalid_query_day_is_not_a_trust_value(day):
    with pytest.raises(ValueError):
        NonOffsettingGoodwillLedger().compute_active_v_good(day)


def test_invalid_restoration_does_not_append_partial_root_cause(monkeypatch):
    monkeypatch.setattr(goodwill, '_REGISTRY', {})
    goodwill.register_method_version('method', current_day=0)
    with pytest.raises(ValueError):
        goodwill.record_root_cause_and_restore('method', 'unknown', current_day=0,
                                               restoration_delta=float('nan'))
    assert goodwill.method_summary('method', 0)['root_cause_events'] == 0
    with pytest.raises(ValueError):
        goodwill.register_method_version('other', current_day=float('nan'))
    assert goodwill.list_known_methods() == ['method']


def test_legacy_rpc_refuses_unscoped_write_in_isolated_process(tmp_path):
    # Import-time storage and ancillary state are confined to the fixture directory.
    script = '''
import json
from loci_engine.mcp_server import handle_rpc_request
from loci_engine.unified_core import NonOffsettingGoodwillLedger
ledger = NonOffsettingGoodwillLedger()
r = handle_rpc_request({'jsonrpc':'2.0','id':7,'method':'record_goodwill',
 'params':{'actor':'asserted-admin','delta':100,'is_formative':True}}, ledger)
print(json.dumps({'response':r, 'value':ledger.compute_active_v_good(0)}))
'''
    env = dict(os.environ)
    env.update(LOCI_DB_PATH=str(tmp_path/'context.db'),
               LOCI_GLASSBOX_PATH=str(tmp_path/'glassbox.jsonl'),
               LOCI_AGENT_REGISTRY=str(tmp_path/'agents.json'),
               LOCI_FEEDBACK_PATH=str(tmp_path/'feedback.jsonl'))
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1])
    result = subprocess.run([sys.executable, '-c', script], cwd=tmp_path, env=env,
                            text=True, capture_output=True, check=True, timeout=20)
    result = json.loads(result.stdout.strip().splitlines()[-1])
    assert result['response']['id'] == 7
    assert result['response']['error']['code'] == -32004
    assert 'result' not in result['response']
    assert result['value'] == 0


@pytest.mark.parametrize('query', [goodwill.get_method_trust, goodwill.method_summary])
def test_unknown_method_query_does_not_hide_invalid_date(query, monkeypatch):
    monkeypatch.setattr(goodwill, '_REGISTRY', {})
    with pytest.raises(ValueError):
        query('unknown', current_day=float('nan'))
