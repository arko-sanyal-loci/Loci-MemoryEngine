"""Synthetic governor/actual bridge-function checks; no hardware, stores or requests."""
import ast
import asyncio
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from loci_engine import gpu_governor as gg


def measured(**changes):
    return dict(can_accept_task=True,within_safety_margin=True,vram_headroom_mb=10000,**changes)


class GovernorFailClosedTests(unittest.TestCase):
    def setUp(self):
        self.nv=patch.object(gg,'get_nvidia_status',return_value=measured()).start()
        self.intel=patch.object(gg,'get_intel_arc_status',return_value={'compute_ready':False}).start()
        self.addCleanup(patch.stopall)
        patch.object(gg,'TASK_QUEUE',[]).start()
        patch.dict(gg.ACTIVE_TASKS,{'nvidia_rtx_5060_ti':[],'intel_arc_b580_pro':[]}).start()

    def test_unsafe_short_or_unknown_nvidia_headroom_never_falls_back(self):
        for change in ({'within_safety_margin':False},{'vram_headroom_mb':0},{'vram_headroom_mb':None},{'vram_headroom_mb':float('nan')},{'vram_headroom_mb':float('inf')},{'vram_headroom_mb':True},{'vram_headroom_mb':10**1000},{'vram_headroom_mb':1e308},{'within_safety_margin':1},{'can_accept_task':1}):
            self.nv.return_value=dict(measured(),**change)
            result=gg.route_inference('fixture-model',1024)
            self.assertTrue(result['queue']);self.assertIsNone(result['endpoint'])

    def test_intel_readiness_and_configured_capacity_are_not_free_memory(self):
        self.nv.return_value={'can_accept_task':False}
        self.intel.return_value={'compute_ready':True,'can_accept_task':True,'within_safety_margin':True,'vram_total_mb':32768}
        self.assertTrue(gg.route_inference('fixture-model',20000)['queue'])
        self.intel.return_value.update(vram_headroom_mb=24000)
        self.assertEqual(gg.route_inference('fixture-model',20000)['gpu'],'intel_arc_b580_pro')

    def test_allocation_uses_same_hold_and_keeps_active_lists_empty(self):
        self.nv.return_value=measured();self.nv.return_value['within_safety_margin']=False
        self.intel.return_value={'compute_ready':True,'can_accept_task':True}
        result=gg.allocate_task('fixture-task',1024)
        self.assertEqual(result['status'],'queued')
        self.assertTrue(all(not tasks for tasks in gg.ACTIVE_TASKS.values()))
        self.assertEqual(len(gg.TASK_QUEUE),1)

    def test_completion_does_not_iterate_a_growing_requeue(self):
        self.nv.return_value={'can_accept_task':False}
        gg.TASK_QUEUE.append({'task_name':'fixture-held','vram_estimate_mb':1024,'preferred_gpu':None,'agent_id':'fixture'})
        real=gg.allocate_task
        def bounded(*args,**kwargs):
            if spy.call_count>2:raise AssertionError('requeue loop continued')
            return real(*args,**kwargs)
        with patch.object(gg,'allocate_task',side_effect=bounded) as spy:
            result=gg.complete_task('fixture-completed','nvidia')
        self.assertEqual(spy.call_count,1);self.assertEqual(result['remaining_queue'],1)
        self.assertEqual(gg.TASK_QUEUE[0]['task_name'],'fixture-held')

    def test_invalid_estimates_refused_without_polling_or_queuing(self):
        for value in (-1,True,float('nan'),float('inf'),1.5,2**31):
            with self.assertRaises(ValueError):gg.route_inference('fixture-model',value)
            with self.assertRaises(ValueError):gg.allocate_task('fixture-task',value)
        self.nv.assert_not_called();self.intel.assert_not_called();self.assertEqual(gg.TASK_QUEUE,[])


class GovernorTelemetryBoundaryTests(unittest.TestCase):
    def test_intel_unknown_memory_stays_unknown_despite_ready_service(self):
        with patch('builtins.open',side_effect=FileNotFoundError),patch.object(gg.os.path,'exists',return_value=True),patch.object(gg.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as command:
            status=gg.get_intel_arc_status()
        self.assertTrue(status['compute_ready']);self.assertIsNone(status['within_safety_margin'])
        self.assertIsNone(status['vram_free_mb']);self.assertIsNone(status['vram_headroom_mb'])
        self.assertEqual(command.call_args.kwargs['timeout'],3)
        with patch.object(gg,'get_nvidia_status',return_value={'within_safety_margin':True,'vram_free_mb':1000}),patch.object(gg,'get_intel_arc_status',return_value=status):combined=gg.get_full_gpu_status()['combined']
        self.assertIsNone(combined['estimated_free_vram_mb']);self.assertIsNone(combined['all_within_safety'])
        self.assertEqual(combined['total_vram_kind'],'configured_capacity_not_observed')

    def test_nvidia_budget_is_capped_by_observed_capacity(self):
        row='55,20,180,0,1000,8000,8'
        with patch.object(gg.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=row)):
            status=gg.get_nvidia_status()
        self.assertEqual(status['safe_vram_mb'],7600)
        self.assertEqual(status['vram_headroom_mb'],6600)
        self.assertFalse(gg._can_plan(status,7000))
        self.assertTrue(gg._can_plan(status,6000))

    def test_nonfinite_or_inconsistent_nvidia_readings_are_unavailable(self):
        for row in ('NaN,20,180,0,1000,16000,8','55,inf,180,0,1000,16000,8','55,20,180,0,-1,16000,8','55,20,180,0,17000,16000,8'):
            with patch.object(gg.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=row)):
                status=gg.get_nvidia_status()
            self.assertIn('error',status)
            self.assertFalse(status.get('within_safety_margin',False))

    def test_service_probe_timeout_is_unready_not_a_hang(self):
        with patch('builtins.open',side_effect=PermissionError),patch.object(gg.subprocess,'run',side_effect=subprocess.TimeoutExpired('fixture',3)):
            status=gg.get_intel_arc_status()
        self.assertFalse(status['compute_ready']);self.assertIsNone(status['within_safety_margin'])


class BridgePreEffectBoundaryTests(unittest.TestCase):
    def test_actual_bridge_function_holds_before_glassbox_or_provider_creation(self):
        # Compile the exact function without importing the module's StorageEngine
        # constructor or optional FastAPI dependency. This is not an ASGI/auth test.
        path=Path(gg.__file__).with_name('sovereign_bridge.py')
        tree=ast.parse(path.read_text());function=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='bridge_ollama_generate')
        function.decorator_list=[]
        class Held(Exception):
            def __init__(self,*,status_code,detail):self.status_code=status_code;self.detail=detail
        learn=Mock(side_effect=AssertionError('no store/message/logging side effect'))
        route=Mock()
        namespace={'OllamaGenerateReq':SimpleNamespace,'HTTPException':Held,'route_inference':route,'OLLAMA_ENDPOINTS':gg.OLLAMA_ENDPOINTS,'OLLAMA_DEFAULT':'invalid-fallback','glassbox_learn':learn}
        exec(compile(ast.Module(body=[function],type_ignores=[]),str(path),'exec'),namespace)
        req=SimpleNamespace(model='fixture',prompt='owned fixture',agent_id='fixture',system=None,temperature=0.7,max_tokens=8)
        cases=(None,{'queue':True,'endpoint':None,'gpu':None},{'endpoint':None,'gpu':'nvidia_rtx_5060_ti'},{'endpoint':'unapproved','gpu':'nvidia_rtx_5060_ti'},{'endpoint':'unapproved','gpu':[]})
        with patch('httpx.AsyncClient',side_effect=AssertionError('no provider client')) as client:
            for result in cases:
                route.return_value=result
                with self.subTest(result=result),self.assertRaises(Held) as caught:
                    asyncio.run(namespace['bridge_ollama_generate'](req))
                self.assertEqual(caught.exception.status_code,503)
            client.assert_not_called();learn.assert_not_called()
