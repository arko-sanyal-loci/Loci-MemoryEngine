"""
loci_engine/reflect.py
-----------------------
Paper 02: Reflection-on-Action — Label-Free Learning from Behavioral Outcomes (LOCI e+r)
Paper 03: Reflection-Gated Crystallization (via ThoughtSpectrum)

The three questions
-------------------
Every reflection is grounded in evidence — not vibes — and answers exactly three questions:

    Q1 — What did I do?
         Derived from: step_type + contract + produced_output.
         Factual summary of the action taken.

    Q2 — How could it have been better?
         Derived from: test_result (failures, errors, warnings).
         If tests all passed, this is "nothing — outcome was correct."

    Q3 — If I had to change one thing to make it better next time, what would it be?
         This is THE LESSON. Stored in the ThoughtSpectrum with fast decay.
         Only crystallized to permanent memory when a later test confirms it.

Surprise signal (Paper 02)
--------------------------
surprise = 1 − P(outcome | prior_belief)
Approximated here as:
    surprise = failed_tests / total_tests          if any tests ran
             = 0.5                                 if no tests (unknown outcome)
             = 0.0                                 if all tests passed

High surprise → lesson starts HOT → surfaces aggressively next time.
Low surprise  → lesson starts MILD → decays faster.

Circuit breaker (Paper 05 compatibility)
----------------------------------------
If ThoughtSpectrum.has_hot_lesson(step_type) returns True, reflect() returns
the existing hot thought without calling the LLM. The lesson is fresh — 
re-reflecting burns tokens for no gain.

LLM integration
---------------
reflect() calls a user-supplied `llm_fn` — a callable that takes a prompt string
and returns the model's response string. This keeps the reflection engine
model-agnostic: wire it to Ollama, the LOCI RAG pipeline, or any other backend.

    def my_ollama_fn(prompt: str) -> str:
        # call ollama, return response text
        ...

    engine = ReflectionEngine(thought_spectrum, llm_fn=my_ollama_fn)

If llm_fn is None, reflect() raises RuntimeError — there is no silent skip.
Reflection without a model is undefined.

Usage
-----
    from loci_engine.thoughts import ThoughtSpectrum
    from loci_engine.reflect import ReflectionEngine

    ts  = ThoughtSpectrum()
    eng = ReflectionEngine(ts, llm_fn=my_ollama_fn)

    # After a build step:
    thought = eng.reflect(
        step_type   = "auth",
        contract    = "Build JWT auth: POST /login returns {token}, GET /me is protected.",
        output      = "Wrote auth.py + middleware.py. 450 lines.",
        test_result = TestResult(total=12, passed=10, failed=2,
                                 failures=["test_expired_token", "test_refresh"]),
    )

    # Before the next auth-type step:
    lessons = eng.recall_lessons("auth")
    # → returns [thought] with lesson text, inject into model context

    # After a later auth step passes all tests:
    eng.crystallize(thought.id, loci_engine_instance,
                    test_outcome="pass",
                    test_evidence="12/12 tests passed. All auth paths verified.")
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field
from typing import Callable, Optional

from .thoughts import ThoughtSpectrum, Thought


# ── Test result container ─────────────────────────────────────────────────────

@dataclass
class TestResult:
    """
    Structured summary of a step's test outcomes.

    Attributes
    ----------
    total    : total number of tests run (0 = no tests)
    passed   : number that passed
    failed   : number that failed
    failures : list of failing test names or error messages (kept short)
    errors   : list of unexpected errors (import errors, crashes, etc.)
    skipped  : tests that were skipped
    raw      : optional raw output snippet (max 1000 chars injected into prompt)
    """
    total: int = 0
    passed: int = 0
    failed: int = 0
    failures: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    skipped: int = 0
    raw: str = ""

    def surprise(self) -> float:
        """
        Paper 02 surprise signal: 1 − P(outcome | prior_belief).
        Approximated as proportion of tests that failed.
        """
        if self.total == 0:
            return 0.5    # no tests run → genuine uncertainty
        return self.failed / self.total

    def all_passed(self) -> bool:
        return self.total > 0 and self.failed == 0 and self.passed == self.total

    def outcome_label(self) -> str:
        if self.total == 0:
            return "untested"
        if self.all_passed():
            return "pass"
        if self.passed == 0:
            return "fail"
        return "partial"


# ── Prompt builders ───────────────────────────────────────────────────────────

def _build_prompt(
    step_type: str,
    contract: str,
    output: str,
    test_result: TestResult,
) -> str:
    """
    Build the three-question reflection prompt.
    Evidence-first: the model answers from facts, not from vibes.
    """
    failure_block = ""
    if test_result.failures:
        items = "\n".join(f"  - {f}" for f in test_result.failures[:10])
        failure_block = f"\nFailing tests:\n{items}"
    if test_result.errors:
        items = "\n".join(f"  - {e}" for e in test_result.errors[:5])
        failure_block += f"\nErrors:\n{items}"

    raw_block = ""
    if test_result.raw:
        trimmed = test_result.raw[:1000]
        raw_block = f"\nRaw test output (trimmed):\n{trimmed}"

    outcome_summary = (
        f"{test_result.passed}/{test_result.total} tests passed"
        if test_result.total > 0
        else "No tests were run."
    )

    prompt = textwrap.dedent(f"""
        You are reflecting on a completed build step. Answer the three questions
        below using ONLY the evidence provided. Do not speculate beyond it.
        Be concrete and brief — one to three sentences per question.

        ── STEP TYPE ──────────────────────────────────────────────────────────
        {step_type}

        ── CONTRACT (what was planned) ────────────────────────────────────────
        {contract.strip()}

        ── OUTPUT (what was produced) ─────────────────────────────────────────
        {output.strip()}

        ── TEST RESULT ────────────────────────────────────────────────────────
        Outcome: {outcome_summary}{failure_block}{raw_block}

        ── QUESTIONS ──────────────────────────────────────────────────────────
        Answer each question on its own line, labelled exactly as shown.

        Q1_WHAT_DID: [What did you do? Summarise the action taken, grounded in OUTPUT.]
        Q2_HOW_BETTER: [How could it have been better? Grounded in TEST RESULT. If all tests passed, write: Nothing — outcome was correct.]
        Q3_ONE_CHANGE: [If you had to change exactly one thing to make it better next time, what would it be? This is the lesson. Be specific.]
    """).strip()

    return prompt


def _parse_response(response: str) -> tuple[str, str, str]:
    """
    Extract Q1, Q2, Q3 answers from the model response.
    Returns (what_did, how_better, lesson).
    Falls back to the full response text if parsing fails.
    """
    lines = response.strip().splitlines()
    q1 = q2 = q3 = ""

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Q1_WHAT_DID:"):
            q1 = stripped[len("Q1_WHAT_DID:"):].strip()
        elif stripped.startswith("Q2_HOW_BETTER:"):
            q2 = stripped[len("Q2_HOW_BETTER:"):].strip()
        elif stripped.startswith("Q3_ONE_CHANGE:"):
            q3 = stripped[len("Q3_ONE_CHANGE:"):].strip()

    # Fallback: if parsing missed something, use the raw response truncated
    if not q1:
        q1 = response[:300]
    if not q2:
        q2 = "Could not parse Q2 from model response."
    if not q3:
        q3 = response[-300:]

    return q1, q2, q3


# ── Reflection engine ─────────────────────────────────────────────────────────

class ReflectionEngine:
    """
    Coordinates reflection-on-action for a build agent.

    Parameters
    ----------
    thought_spectrum : ThoughtSpectrum
        The fast-decaying thought store this engine writes to.
    llm_fn : Callable[[str], str]
        A function that takes a prompt string and returns the model's response.
        Must be provided — there is no silent no-op fallback.
    """

    def __init__(
        self,
        thought_spectrum: ThoughtSpectrum,
        llm_fn: Callable[[str], str],
    ) -> None:
        if llm_fn is None:
            raise ValueError(
                "llm_fn is required. ReflectionEngine has no silent fallback — "
                "pass a callable that wraps your Ollama / LOCI RAG backend."
            )
        self._ts = thought_spectrum
        self._llm = llm_fn

    # ── Core: reflect ─────────────────────────────────────────────────────────

    def reflect(
        self,
        step_type: str,
        contract: str,
        output: str,
        test_result: TestResult,
        goal_id: Optional[str] = None,
    ) -> Thought:
        """
        Run reflection for a completed build step.

        Circuit breaker: if there is already a HOT lesson for this step_type,
        return it immediately without calling the LLM.

        Otherwise:
        1. Build the evidence-grounded three-question prompt.
        2. Call llm_fn to get the model's answers.
        3. Parse Q1, Q2, Q3 from the response.
        4. Store the thought in ThoughtSpectrum with surprise-scaled heat.
        5. Return the Thought.

        Parameters
        ----------
        step_type   : coarse label for the step, e.g. "auth", "schema", "api_route"
        contract    : what was planned (the step's input specification)
        output      : what was produced (a description of the code/result)
        test_result : TestResult — the actual test outcomes, grounded evidence
        goal_id     : optional link to the parent goal

        Returns
        -------
        Thought — the stored reflection. Inject thought.lesson into the next
        step's model context via recall_lessons().
        """
        # ── Circuit breaker ──────────────────────────────────────────────────
        if self._ts.has_hot_lesson(step_type):
            hot_lessons = self._ts.recall_lessons(step_type, top_k=1)
            if hot_lessons:
                return hot_lessons[0]

        # ── Build + call prompt ──────────────────────────────────────────────
        prompt = _build_prompt(step_type, contract, output, test_result)
        response = self._llm(prompt)

        # ── Parse ────────────────────────────────────────────────────────────
        what_did, how_better, lesson = _parse_response(response)

        # ── Store ────────────────────────────────────────────────────────────
        surprise = test_result.surprise()
        thought = self._ts.store(
            step_type=step_type,
            what_did=what_did,
            how_better=how_better,
            lesson=lesson,
            surprise=surprise,
            goal_id=goal_id,
        )
        return thought

    # ── Recall ────────────────────────────────────────────────────────────────

    def recall_lessons(self, step_type: str, top_k: int = 3) -> list[Thought]:
        """
        Return up to top_k hot/mild lessons for this step_type.
        Call this before starting a step to inject relevant past lessons into context.
        """
        return self._ts.recall_lessons(step_type, top_k=top_k)

    def format_lessons_for_context(self, step_type: str, top_k: int = 3) -> str:
        """
        Return a ready-to-inject context block of lessons for step_type.
        Returns an empty string if no lessons exist.

        Example output:
            Past lessons for step type 'auth' (inject before generating):
            1. [HOT 0.87] Use bcrypt work factor ≥ 12; factor 10 caused timing-attack test failures.
            2. [MILD 0.41] Always test token expiry with a 1-second-ago timestamp, not just zero.
        """
        lessons = self.recall_lessons(step_type, top_k=top_k)
        if not lessons:
            return ""
        lines = [f"Past lessons for step type '{step_type}' (inject before generating):"]
        for i, t in enumerate(lessons, 1):
            lines.append(f"  {i}. [{t.tier()} {t.heat:.2f}] {t.lesson}")
        return "\n".join(lines)

    # ── Crystallization ───────────────────────────────────────────────────────

    def crystallize(
        self,
        thought_id: str,
        loci_engine,
        test_outcome: str,
        test_evidence: str,
    ) -> Optional[str]:
        """
        Promote a thought's lesson to permanent fact memory.

        MUST be called by the TEST RUNNER, not by the model itself.
        The model never calls this — doing so would violate Paper 03's
        anti-hallucination invariant.

        Parameters
        ----------
        thought_id    : id of the Thought to crystallize
        loci_engine   : LociEngine instance (from loci_engine/__init__.py)
        test_outcome  : "pass" | "partial" (anything else is a no-op)
        test_evidence : short raw test output confirming the outcome

        Returns
        -------
        fact_id written to permanent store, or None if crystallization was skipped.
        """
        return self._ts.crystallize(
            thought_id=thought_id,
            engine=loci_engine,
            test_outcome=test_outcome,
            test_evidence=test_evidence,
        )

    # ── Maintenance ───────────────────────────────────────────────────────────

    def prune(self) -> int:
        """Remove cold, non-crystallized thoughts. Returns count pruned."""
        return self._ts.prune_cold()

    def stats(self) -> dict:
        """Delegate to ThoughtSpectrum.stats()."""
        return self._ts.stats()


# ── Convenience: build a minimal Ollama-backed llm_fn ─────────────────────────

def make_ollama_llm_fn(
    model: str = "llama3.2",
    host: str = "http://127.0.0.1:11434",
    timeout: int = 60,
) -> Callable[[str], str]:
    """
    Returns a simple llm_fn that calls Ollama's /api/generate endpoint.
    Requires the `requests` package and a running Ollama server.

    Usage:
        llm_fn = make_ollama_llm_fn(model="qwen2.5-coder:14b")
        engine = ReflectionEngine(thought_spectrum, llm_fn=llm_fn)
    """
    try:
        import requests  # type: ignore
    except ImportError as e:
        raise ImportError(
            "requests is required for make_ollama_llm_fn. "
            "pip install requests --break-system-packages"
        ) from e

    def _call(prompt: str) -> str:
        resp = requests.post(
            f"{host}/api/generate",
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json().get("response", "")

    return _call
