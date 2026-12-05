"""
Legacy public/synthetic inference broker; private dispatch is NOT enabled.

Construction never contacts a provider. An attached LOCI source is rejected before
pool allocation, and stage_memories always fails closed: a step type is not
principal/workspace/consent authority. Explicit Job.context is caller-supplied text,
not verified private-memory disclosure. Use a separately reviewed scoped dispatcher
before any real user's data reaches an inference endpoint.

Each instance requires an explicit finite per-device budget and one model.
Configured model/KV/staging estimates are not hardware telemetry, pooled VRAM,
Ollama parallelism validation or an optimized allocation. Atomic reservations
enforce those configured estimates and grade caps only. New contracts are graded
rather than replaced by old step-type predictions. Speculative blueprint dispatch
is disabled until scoped step identity/fencing/nonblocking admission exist.

Cancellation discards output if it wins the terminal transition, but does not
prove remote computation stopped. A reservation survives an unpublished Future
and canceled in-flight work. Transport errors, invalid completion and uncertain
executor submission quarantine capacity as UNKNOWN; result raises
UnknownCompletionError. There is no retry/reset/release API. This state is
in-memory only: process restart/new Broker is NOT reconciliation or proof that
the provider stopped. A durable authenticated executor/admission service is still
required before runtime integration. Metadata retention is not bounded here.

Admission and HTTP each use the job timeout; this is not a single preemptive
wall-time bound. A synchronous provider or callback may outlive local cancellation.
Callbacks have no exactly-once/destination acknowledgement guarantee. shutdown
does not terminate a remote model. No OAuth, owner inference, private recall,
global workload fencing or cloud fallback is supplied by this library.

See docs/reviews/broker-guards-20261205.md for source/runtime evidence and limits.
"""

from __future__ import annotations

import threading
import time
import uuid
import math
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Optional

try:
    import requests  # type: ignore
except ImportError as e:
    raise ImportError(
        "requests is required for the LOCI broker. "
        "Install requests in the isolated broker environment."
    ) from e

from .complexity import ComplexityGrader


# ── Enums and constants ───────────────────────────────────────────────────────

class JobStatus(Enum):
    PENDING     = auto()   # queued, not yet dispatched to Ollama
    RUNNING     = auto()   # Ollama call in flight
    DONE        = auto()   # completed, result available
    CANCELLED   = auto()   # cancelled before or during Ollama call
    FAILED      = auto()   # Ollama returned an error
    UNKNOWN     = auto()   # provider completion uncertain; reservation quarantined


class UnscopedMemoryError(ValueError):
    """Legacy recall cannot establish principal/workspace/consent authority."""


class UnknownCompletionError(RuntimeError):
    """Do not retry or reuse uncertain provider capacity without reconciliation."""


# Conservative VRAM estimates. Override via Broker constructor.
# Adjust for your model and context length.
DEFAULT_MODEL_VRAM_GB: float = 9.0     # weight share per model (not per slot)
DEFAULT_KV_CACHE_GB: float  = 1.5     # KV cache per active slot (see ComplexityGrader.kv_cache_gb)
DEFAULT_STAGING_GB: float   = 0.5     # LOCI hot-tier staging buffer per slot

# LOCI 3-Tier Model Fleet — Billo Tech dual-GPU topology
# ───────────────────────────────────────────────────────
# Each tier is a SEPARATE Broker instance with its own model and VRAM budget.
# Never mix model weights inside one Broker (the constructor guards this).
# Dispatch to the correct tier via ComplexityGrader.model_tier(grade).
#
#   Tier     Grades   Model                    VRAM   Device / Backend
#   ───────  ──────   ──────────────────────── ──────  ────────────────────────────────
#   small    1–4      qwen2.5-coder:14b-q4_k_m  ~9 GB  RTX 5060 Ti, Ollama :11434
#   medium   5–7      codestral:22b-q4_k_m      ~12 GB RTX 5060 Ti, Ollama :11434
#   large    8–10     qwen2.5-coder:32b-q4_k_m  ~20 GB Intel Arc B70, IPEX-LLM :11435
#
# Throughput estimates (tok/s, unloaded device):
#   small  → 45–55 t/s  (3 parallel slots, 448 GB/s GDDR7)
#   medium → 22–28 t/s  (1–2 slots; 16 GB leaves ~3.5 GB for KV + staging)
#   large  → 18–22 t/s  (1 slot; 608 GB/s GDDR6, 32 GB headroom)
#
# See loci_proxy/proxy_config.yaml for the per-device YAML routing table.
# See loci_engine/complexity.py for grade-band definitions.
#
# TIER_MODEL_MAP values are None here because each Broker is instantiated
# with its own model string directly — no same-Broker tier override is used.
TIER_MODEL_MAP: dict[str, Optional[str]] = {
    "small"  : None,   # qwen2.5-coder:14b  — set via Broker(model="qwen2.5-coder:14b-q4_k_m")
    "medium" : None,   # codestral:22b       — set via Broker(model="codestral:22b-q4_k_m")
    "large"  : None,   # qwen2.5-coder:32b   — set via Broker(model="qwen2.5-coder:32b-q4_k_m", ...)
}


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class Job:
    """
    A unit of work for the broker.

    Attributes
    ----------
    step_type   : CARD category label, e.g. "auth", "schema", "api_route"
    prompt      : the full prompt to send to Ollama
    context     : injected LOCI memory block (from stage_memories); prepended
                  to the prompt before dispatch
    goal_id     : optional parent goal id for GCSD heat retention
    speculative : True if this job was launched speculatively by the blueprint
    contract    : human-readable description of what the step must produce;
                  used by ComplexityGrader to grade the job before dispatch
    timeout     : seconds to wait for Ollama to respond (default 120)
    callback    : optional callable(job_id, result_text) called on completion
    """
    step_type   : str
    prompt      : str
    context     : str   = ""
    goal_id     : Optional[str] = None
    speculative : bool  = False
    contract    : str   = ""   # used for complexity grading
    timeout     : int   = 120
    callback    : Optional[Callable[[str, str], None]] = None

    # Set by broker on submission
    id          : str   = field(default_factory=lambda: str(uuid.uuid4()))

    # Set by broker after grading
    complexity_grade : Optional[int]  = field(default=None, repr=False)
    model_tier       : Optional[str]  = field(default=None, repr=False)


@dataclass
class Blueprint:
    """
    Dependency map for speculative dispatch.

    steps : dict[step_id, StepSpec]
    """

    @dataclass
    class StepSpec:
        step_type  : str
        contract   : str             # what the step must produce
        depends_on : list[str]       # step_ids that must complete first

    steps: dict[str, "Blueprint.StepSpec"] = field(default_factory=dict)

    def ready_steps(self, completed: set[str]) -> list[str]:
        """
        Return step_ids whose dependencies are all in `completed`.
        """
        return [
            sid for sid, spec in self.steps.items()
            if sid not in completed
            and all(dep in completed for dep in spec.depends_on)
        ]


# ── Internal slot record ──────────────────────────────────────────────────────

@dataclass
class _Slot:
    job_id     : str
    status     : JobStatus
    future     : Optional[Future]
    cancel_evt : threading.Event  = field(default_factory=threading.Event)
    result     : Optional[str]    = None
    error      : Optional[str]    = None
    started_at : float            = field(default_factory=time.time)
    ended_at   : Optional[float]  = None
    grade      : Optional[int]    = None   # complexity grade (1-10)
    model_tier : Optional[str]    = None   # small / medium / large / max
    kv_budget  : float            = DEFAULT_KV_CACHE_GB
    speculative: bool            = False
    reserved   : bool            = False


# ── Broker ────────────────────────────────────────────────────────────────────

class Broker:
    """
    Embedded LOCI job broker.

    Parameters
    ----------
    ollama_host    : Ollama server URL
    model          : model name as known to Ollama (e.g. "qwen2.5-coder:14b")
    max_slots      : maximum parallel Ollama slots (match OLLAMA_NUM_PARALLEL)
    vram_gb_total  : total VRAM in GB on the target device
    model_vram_gb  : VRAM occupied by model weights (shared, counted once)
    kv_cache_gb    : VRAM per active slot for KV cache (overridden per-job
                     by ComplexityGrader.kv_cache_gb(grade))
    staging_gb     : VRAM reserved per slot for LOCI hot-tier staging
    loci_engine    : rejected; legacy ambient recall has no tenant/consent boundary
    ollama_timeout : HTTP timeout for Ollama calls in seconds
    tier_models    : optional dict[tier, model_name] to override TIER_MODEL_MAP
    """

    def __init__(
        self,
        ollama_host   : str   = "http://127.0.0.1:11434",
        model         : str   = "llama3.2",
        max_slots     : int   = 4,
        vram_gb_total : Optional[float] = None,
        model_vram_gb : float = DEFAULT_MODEL_VRAM_GB,
        kv_cache_gb   : float = DEFAULT_KV_CACHE_GB,
        staging_gb    : float = DEFAULT_STAGING_GB,
        loci_engine   = None,
        ollama_timeout: int   = 120,
        tier_models   : Optional[dict[str, Optional[str]]] = None,
    ) -> None:
        # Admission must precede pool allocation or any provider activity. There
        # is deliberately no boolean bypass for legacy ambient memory staging.
        if loci_engine is not None:
            raise UnscopedMemoryError(
                "Unscoped LOCI recall is disabled; a separately authorized scoped adapter is required.")
        if (type(vram_gb_total) not in (int, float) or not math.isfinite(vram_gb_total)
                or vram_gb_total <= 0):
            raise ValueError("An explicit finite per-device VRAM budget is required; devices are not pooled.")
        if type(max_slots) is not int or not 1 <= max_slots <= 64:
            raise ValueError("An integer slot count in 1–64 is required.")
        for value, minimum in ((model_vram_gb, 0), (kv_cache_gb, 0)):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= minimum:
                raise ValueError("Finite positive model/KV estimates required.")
        if type(staging_gb) not in (int, float) or not math.isfinite(staging_gb) or staging_gb < 0:
            raise ValueError("Finite nonnegative staging estimate required.")
        routes = {**TIER_MODEL_MAP, **(tier_models or {})}
        if any(value is not None and value != model for value in routes.values()):
            raise ValueError("Mixed-model weights are not accounted for; use separate reviewed lane admission.")
        self.host          = ollama_host.rstrip("/")
        self.model         = model
        self.max_slots     = max_slots
        self.vram_total    = vram_gb_total
        self.model_vram    = model_vram_gb
        self.kv_per_slot   = kv_cache_gb
        self.staging_per_slot = staging_gb
        self.loci          = loci_engine
        self.timeout       = ollama_timeout
        self.tier_models   = routes

        self._lock         = threading.Lock()
        self._slots        : dict[str, _Slot] = {}   # job_id → _Slot
        self._executor     = ThreadPoolExecutor(max_workers=max_slots)
        self._completed    : set[str] = set()         # step_ids done (for blueprint)
        self._shutdown     = False

        # ComplexityGrader — shared, thread-safe (pure reads after init)
        self._grader       = ComplexityGrader()

        # Construction never warms/loads a model. Only explicit submit calls
        # may contact a provider; this legacy library is not a private dispatcher.

    # ── Complexity routing ────────────────────────────────────────────────────

    def _validate_model_routes(self) -> None:
        """Fail closed if tier routes were changed after construction."""
        if any(value is not None and value != self.model
               for value in self.tier_models.values()):
            raise ValueError(
                "Mixed-model weights are not accounted for; use separate reviewed lane admission."
            )

    def _grade_job(self, job: Job) -> tuple[int, str, float]:
        """
        Grade a job's complexity and return (grade, tier, kv_budget_gb).

        Uses predict_or_grade: fast-path when history for step_type exists
        (Arko's ±1 observation), otherwise grades the contract text.
        """
        self._validate_model_routes()
        if job.contract:
            grade = self._grader.grade_contract(job.contract, job.step_type)
        elif job.step_type and self._grader.predict(job.step_type) is not None:
            grade = int(round(self._grader.predict(job.step_type)))
        else:
            grade = 3   # conservative default: medium-low

        tier     = ComplexityGrader.model_tier(grade)
        kv_gb    = ComplexityGrader.kv_cache_gb(grade)
        return grade, tier, kv_gb

    def _model_for_tier(self, tier: str) -> str:
        """
        Return the Ollama model name for the given tier, falling back to
        the default model if no override is configured.
        """
        override = self.tier_models.get(tier)
        return override if override else self.model

    def _max_parallel_for_grade(self, grade: int) -> int:
        """
        How many concurrent slots should this grade class be allowed?
        Uses ComplexityGrader.max_parallel() clamped to self.max_slots.
        """
        return min(ComplexityGrader.max_parallel(grade), self.max_slots)

    # ── VRAM budget ───────────────────────────────────────────────────────────

    @staticmethod
    def _occupies(slot: _Slot) -> bool:
        # Local cancellation does not prove an in-flight provider stopped.
        return (slot.reserved or slot.status in (JobStatus.RUNNING, JobStatus.PENDING, JobStatus.UNKNOWN)
                or (slot.status != JobStatus.DONE
                    and slot.future is not None and not slot.future.done()))

    def _vram_used(self) -> float:
        """
        Approximate VRAM in use: model weights (once) + per-slot budgets.
        Each slot tracks its own kv_budget so higher-grade slots cost more.
        """
        with self._lock:
            slot_cost = sum(
                s.kv_budget + self.staging_per_slot
                for s in self._slots.values()
                if self._occupies(s)
            )
        return self.model_vram + slot_cost

    def _has_spare_slot(self, next_kv_gb: float = DEFAULT_KV_CACHE_GB) -> bool:
        with self._lock:
            active = [s for s in self._slots.values() if self._occupies(s)]
            projected = self.model_vram + sum(s.kv_budget + self.staging_per_slot for s in active)
            return (len(active) < self.max_slots
                    and projected + next_kv_gb + self.staging_per_slot <= self.vram_total)

    def _reserve_slot(self, slot: _Slot) -> bool:
        """One atomic configured-capacity reservation, not hardware admission."""
        with self._lock:
            if self._shutdown:
                raise RuntimeError("Broker is shut down.")
            if slot.job_id in self._slots:
                raise ValueError("Job ID was already submitted; no automatic replay.")
            active = [s for s in self._slots.values() if self._occupies(s)]
            cap = min([self.max_slots, self._max_parallel_for_grade(slot.grade)]
                      + [self._max_parallel_for_grade(s.grade) for s in active])
            used = self.model_vram + sum(s.kv_budget + self.staging_per_slot for s in active)
            if len(active) >= cap or used + slot.kv_budget + self.staging_per_slot > self.vram_total:
                return False
            slot.status = JobStatus.RUNNING
            slot.reserved = True
            self._slots[slot.job_id] = slot
            return True

    # ── Memory staging ────────────────────────────────────────────────────────

    def stage_memories(self, step_type: str, top_k: int = 5) -> str:
        """
        No ambient recall. A step type is not user/workspace/consent authority.
        No source absence or retrieval failure is reported as successful recall.
        """
        raise UnscopedMemoryError(
            "Step-type recall is disabled; no reviewed scoped memory adapter is configured.")

    # ── Core: submit ──────────────────────────────────────────────────────────

    def submit(self, job: Job) -> str:
        """
        Submit a job. Returns the job_id.

        Before dispatch the broker:
          1. Grades the job's complexity (or predicts from step_type history).
          2. Selects the model tier and KV cache budget for that grade.
          3. Waits for a VRAM-aware free slot sized for this grade.
          4. Stages LOCI memories if not already provided.

        Does NOT block until the job is done — use result(job_id) for that.
        """
        if self._shutdown:
            raise RuntimeError("Broker is shut down.")
        if self.loci is not None:
            # Also reject a source attached after construction, even if context
            # was supplied explicitly and would skip stage_memories below.
            raise UnscopedMemoryError("Unscoped memory sources cannot enter dispatch.")
        if type(job.timeout) not in (int, float) or not math.isfinite(job.timeout) or job.timeout <= 0:
            raise ValueError("Finite positive job timeout required.")

        # ── 1. Grade complexity and pick model tier ───────────────────────────
        grade, tier, kv_gb = self._grade_job(job)
        job.complexity_grade = grade
        job.model_tier       = tier
        model_name           = self._model_for_tier(tier)
        if model_name != self.model:
            raise ValueError("A changed model route cannot reuse another model's weight budget.")

        # ── 3. Build full prompt ──────────────────────────────────────────────
        full_prompt = (job.context + job.prompt).strip()

        # ── 4. Wait for a free slot sized for this grade ──────────────────────
        cancel_evt = threading.Event()
        slot = _Slot(
            job_id     = job.id,
            status     = JobStatus.PENDING,
            future     = None,
            cancel_evt = cancel_evt,
            grade      = grade,
            model_tier = tier,
            kv_budget  = kv_gb,
            speculative = job.speculative,
        )
        if self.model_vram + kv_gb + self.staging_per_slot > self.vram_total:
            raise ValueError("Job exceeds configured single-device capacity.")
        deadline = time.monotonic() + job.timeout
        backoff = 0.05
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError("Configured-capacity admission timed out; no provider call made.")
            if self._reserve_slot(slot):
                break
            time.sleep(min(backoff, max(0, deadline - time.monotonic())))
            backoff = min(backoff * 1.5, 2.0)

        # ── 5. Dispatch to thread pool ────────────────────────────────────────
        try:
            future = self._executor.submit(self._run_job, job.id, full_prompt, model_name,
                                           cancel_evt, job.timeout, job.callback)
        except Exception:
            with self._lock:
                slot.cancel_evt.set()
                slot.status = JobStatus.UNKNOWN
                slot.ended_at = time.time()
                slot.error = "Executor submission uncertain"
            raise
        with self._lock:
            self._slots[job.id].future = future
            # A fast worker may already be DONE/FAILED/CANCELLED. Never replace
            # that terminal status with RUNNING after its Future is returned.

        return job.id

    # ── Core: result ──────────────────────────────────────────────────────────

    def result(self, job_id: str, timeout: Optional[float] = None) -> Optional[str]:
        """
        Block until job_id is done and return its result text.
        Returns None if the job was cancelled or failed before dispatch.
        Raises UnknownCompletionError if provider completion is uncertain.
        Raises KeyError if job_id is unknown.
        Raises TimeoutError if timeout is set and exceeded.
        """
        if timeout is not None and (type(timeout) not in (int, float)
                                    or not math.isfinite(timeout) or timeout < 0):
            raise ValueError("Finite nonnegative result timeout required.")
        deadline = time.monotonic() + timeout if timeout is not None else None
        while True:
            with self._lock:
                slot = self._slots.get(job_id)
            if slot is None:
                raise KeyError(f"Unknown job_id: {job_id}")
            if slot.status == JobStatus.UNKNOWN:
                raise UnknownCompletionError(
                    f"Completion unknown for job {job_id}; do not retry or assume capacity is free.")
            if slot.status in (JobStatus.DONE, JobStatus.CANCELLED, JobStatus.FAILED):
                return slot.result
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(f"result() timed out for job {job_id}")
            time.sleep(0.05)

    # ── Core: cancel ──────────────────────────────────────────────────────────

    def cancel(self, job_id: str) -> bool:
        """
        Cancel a job. If it hasn't started yet, it's removed from the queue.
        If it's already running, the cancel event is set and the result
        is discarded when Ollama replies. Returns True if cancellation was
        registered, False if the job was already done.
        """
        with self._lock:
            slot = self._slots.get(job_id)
            if slot is None:
                return False
            if slot.status in (JobStatus.DONE, JobStatus.CANCELLED, JobStatus.FAILED, JobStatus.UNKNOWN):
                return False
            slot.cancel_evt.set()
            slot.status = JobStatus.CANCELLED
            slot.ended_at = time.time()
        return True

    # ── Speculative dispatch ──────────────────────────────────────────────────

    def speculative_dispatch(
        self,
        blueprint: Blueprint,
        current_step_id: str,
        prompt_fn: Callable[[str, str], str],
    ) -> list[str]:
        """Disabled until scoped step identity, fencing and nonblocking admission exist."""
        raise RuntimeError(
            "Legacy speculative dispatch is disabled; blueprint step IDs and job IDs "
            "do not provide scoped deduplication or execution authority.")

    def mark_complete(self, step_id: str) -> None:
        """
        Retain a legacy public diagnostic marker; it grants no execution
        authority and does not reactivate speculative dispatch.
        """
        self._completed.add(step_id)

    # ── Status ────────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        with self._lock:
            slots = list(self._slots.values())
        grade_dist = self._grader.distribution()
        return {
            "total_submitted"  : len(slots),
            "running"          : sum(1 for s in slots if s.status == JobStatus.RUNNING),
            "pending"          : sum(1 for s in slots if s.status == JobStatus.PENDING),
            "done"             : sum(1 for s in slots if s.status == JobStatus.DONE),
            "cancelled"        : sum(1 for s in slots if s.status == JobStatus.CANCELLED),
            "failed"           : sum(1 for s in slots if s.status == JobStatus.FAILED),
            "unknown"          : sum(1 for s in slots if s.status == JobStatus.UNKNOWN),
            "reserved_slots"   : sum(1 for s in slots if self._occupies(s)),
            "capacity_is_estimated": True,
            "private_memory_authorized": False,
            "vram_used_gb"     : round(self._vram_used(), 2),
            "vram_free_gb"     : round(self.vram_total - self._vram_used(), 2),
            "max_slots"        : self.max_slots,
            "completed_steps"  : len(self._completed),
            "complexity_gradient": self._grader.gradient(),
            "grade_distribution" : grade_dist,
        }

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def shutdown(self, wait: bool = True) -> None:
        """
        Cancel all pending/speculative jobs and shut down the thread pool.
        """
        self._shutdown = True
        with self._lock:
            pending = [
                jid for jid, s in self._slots.items()
                if s.status in (JobStatus.PENDING, JobStatus.RUNNING)
                and s.speculative  # cancel speculative only; leave real jobs
            ]
        for jid in pending:
            self.cancel(jid)
        self._executor.shutdown(wait=wait)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _run_job(
        self,
        job_id    : str,
        prompt    : str,
        model_name: str,
        cancel_evt: threading.Event,
        timeout   : int,
        callback  : Optional[Callable[[str, str], None]],
    ) -> None:
        """
        Worker function — runs in thread pool.
        Calls Ollama with the complexity-routed model, watches cancel_evt,
        writes result back to slot.
        """
        with self._lock:
            if job_id not in self._slots:
                return
            slot = self._slots[job_id]

        provider_started = False
        provider_complete = False
        try:
            if cancel_evt.is_set():
                with self._lock:
                    slot.status = JobStatus.CANCELLED
                    slot.ended_at = time.time()
                return
            provider_started = True
            resp = requests.post(
                f"{self.host}/api/generate",
                json={
                    "model"      : model_name,   # complexity-routed
                    "prompt"     : prompt,
                    "stream"     : False,
                    "keep_alive" : "10m",
                },
                timeout=timeout,
            )
            resp.raise_for_status()

            data = resp.json()
            if (type(data) is not dict or type(data.get("response")) is not str
                    or data.get("done") is not True or data.get("model") != model_name
                    or data.get("done_reason") != "stop"
                    or data.get("truncated", False) is not False):
                raise ValueError("Invalid provider response")
            text = data["response"]
            provider_complete = True
            with self._lock:
                # Cancellation and terminal delivery decision are one transition.
                # A slow JSON parse cannot resurrect a cancelled job/callback.
                if cancel_evt.is_set():
                    slot.status = JobStatus.CANCELLED
                    slot.ended_at = time.time()
                    return
                slot.reserved = False  # validated provider is finished before callbacks
                slot.result   = text
                slot.status   = JobStatus.DONE
                slot.ended_at = time.time()

            if callback:
                try:
                    callback(job_id, text)
                except Exception:
                    pass   # callbacks never crash the broker

        except (requests.exceptions.RequestException, ValueError, TypeError) as exc:
            with self._lock:
                # A disconnected/timed-out client does not prove the server
                # stopped. No retry/release/reset API is provided here.
                slot.status   = JobStatus.UNKNOWN
                slot.error    = type(exc).__name__
                slot.ended_at = time.time()
        finally:
            with self._lock:
                if provider_started and not provider_complete:
                    slot.status = JobStatus.UNKNOWN
                    slot.error = slot.error or "Provider completion uncertain"
                if slot.status != JobStatus.UNKNOWN:
                    slot.reserved = False
