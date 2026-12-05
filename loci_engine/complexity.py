"""
loci_engine/complexity.py
--------------------------
Complexity grading for the LOCI broker.

WHAT IT DOES
------------
Every chunk of work — a build step, a generated file, a code block — gets a
numeric complexity grade from 1 to 10. The grade is heat-mapped so the broker
can:

  - Pack low-grade jobs (1–5) together on the 14B model, several in parallel
  - Route high-grade jobs (6–10) to a larger model or give them more KV cache room
  - Predict next-step complexity from the blueprint (Arko's ±1 observation:
    chunks in the same step_type cluster tightly, so one sample calibrates the rest)

GRADING SCALE — 3-Tier Model Fleet (Billo Tech dual-GPU topology)
----------------------------------------------------------------------
Grade  Band    Model                 Device                  Typical content
1–4    Cool    qwen2.5-coder:14b     RTX 5060 Ti (Ollama)    Config, CRUD, boilerplate,
                                                              simple auth, data models
5–7    Warm    codestral:22b         RTX 5060 Ti (Ollama)    Auth flows, algorithms,
                                                              state machines, protocol impls
8–10   Hot     qwen2.5-coder:32b     Intel Arc B70 (IPEX)    Architecture decisions,
                                                              security-critical paths, novel

HOW GRADES ARE COMPUTED
-----------------------
Two paths, in priority order:

1. Static analysis (no LLM call, instant):
   Applied to actual code. Counts cyclomatic complexity heuristics —
   nesting depth, branch count, line count, import breadth — and maps
   to a 1–10 grade. Fast enough to run on every generated chunk.

2. LLM-based grading (optional, one cheap call):
   Applied to a contract or prompt before the code exists. A one-line
   system prompt asks for a single integer 1–10. Use a small fast model
   (llama3.2:3b works fine) so it doesn't eat a valuable slot.

HEAT MAPPING
------------
Complexity heat mirrors LOCI's thermal model but on a different axis:
  - Grades 1–4  → heat 0.20 (COOL — 14B, up to 4 parallel, 5060 Ti)
  - Grades 5–7  → heat 0.55 (WARM — Codestral:22B, 2 parallel, 5060 Ti)
  - Grades 8–10 → heat 0.90 (HOT  — 32B Q4, sole slot, Arc B70)

The broker uses this to decide which model and how many parallel peers
a step gets. Each tier is a separate Broker instance; never mix model
weights inside a single Broker (see BrokerFleet dispatch pattern).

USAGE
-----
    from loci_engine.complexity import ComplexityGrader

    grader = ComplexityGrader()

    # Grade a contract before the code exists
    grade = grader.grade_contract("Build JWT auth with refresh tokens and rotation")
    # → 7

    # Grade generated code after it exists
    grade = grader.grade_code(generated_python_string)
    # → 6

    # Get the heat value for slot routing
    heat = ComplexityGrader.heat(grade)
    # → 0.75

    # Get the recommended model tier
    tier = ComplexityGrader.model_tier(grade)
    # → "large"   ("small" | "medium" | "large" | "max")

    # Cluster grades from a completed step_type (Arko's ±1 observation)
    grader.record(step_type="auth", grade=7)
    expected = grader.predict("auth")
    # → 7  (or the mean of past grades for this step_type)
"""

from __future__ import annotations

import ast
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional


# ── Heat mapping ──────────────────────────────────────────────────────────────

# Maps grade bands to complexity heat values in (0, 1)
# 3-tier fleet: 14B (cool) → Codestral:22B (warm) → 32B Q4 (hot)
_GRADE_HEAT = {
    (1, 4):  0.20,   # COOL  — qwen2.5-coder:14b, 5060 Ti, batch freely
    (5, 7):  0.55,   # WARM  — codestral:22b, 5060 Ti, standard slot
    (8, 10): 0.90,   # HOT   — qwen2.5-coder:32b, Arc B70, sole slot
}

# Maps grade bands to model tier labels
_GRADE_TIER = {
    (1, 4):  "small",    # qwen2.5-coder:14b  → RTX 5060 Ti (Ollama :11434)
    (5, 7):  "medium",   # codestral:22b       → RTX 5060 Ti (Ollama :11434)
    (8, 10): "large",    # qwen2.5-coder:32b   → Intel Arc B70 (IPEX-LLM :11435)
}


def _band(grade: int) -> tuple[int, int]:
    """Return the heat-map band for a grade."""
    grade = max(1, min(10, grade))
    for band in _GRADE_HEAT:
        lo, hi = band
        if lo <= grade <= hi:
            return band
    return (3, 5)   # safe default


# ── Static code grader ────────────────────────────────────────────────────────

class _StaticGrader:
    """
    Heuristic grade from Python source code.
    No external calls; runs in microseconds.
    """

    def grade(self, source: str) -> int:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            # Not valid Python — grade by raw text heuristics
            return self._text_grade(source)

        score = 0

        # Line count
        lines = source.strip().splitlines()
        n = len(lines)
        if n < 20:   score += 1
        elif n < 60: score += 2
        elif n < 150:score += 3
        elif n < 350:score += 4
        else:        score += 5

        # Nesting depth
        depth = self._max_depth(tree)
        if depth >= 5:   score += 3
        elif depth >= 3: score += 2
        elif depth >= 2: score += 1

        # Branch count (if / for / while / with / try)
        branches = sum(
            isinstance(n, (ast.If, ast.For, ast.While, ast.With, ast.Try))
            for n in ast.walk(tree)
        )
        if branches >= 15:  score += 2
        elif branches >= 6: score += 1

        # Import breadth (many imports = many dependencies)
        imports = sum(
            isinstance(n, (ast.Import, ast.ImportFrom))
            for n in ast.walk(tree)
        )
        if imports >= 10: score += 1

        # Async / threading / multiprocessing → adds complexity
        has_async = any(isinstance(n, (ast.AsyncFunctionDef, ast.Await)) for n in ast.walk(tree))
        if has_async: score += 1

        # Class count
        classes = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
        if classes >= 3: score += 1

        return max(1, min(10, score))

    def _max_depth(self, tree: ast.AST, depth: int = 0) -> int:
        max_d = depth
        for child in ast.iter_child_nodes(tree):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef,
                                  ast.ClassDef, ast.If, ast.For, ast.While,
                                  ast.With, ast.Try)):
                max_d = max(max_d, self._max_depth(child, depth + 1))
        return max_d

    def _text_grade(self, text: str) -> int:
        """Fallback for non-Python content (SQL, JSON, Markdown, etc.)"""
        lines = text.strip().splitlines()
        n = len(lines)
        if n < 10:   return 1
        if n < 30:   return 2
        if n < 80:   return 3
        if n < 200:  return 5
        return 7


# ── Contract grader (keyword heuristics + optional LLM) ──────────────────────

_COMPLEXITY_KEYWORDS = {
    # each keyword adds to a raw score; mapped to grade at the end
    "jwt": 2, "oauth": 3, "refresh token": 3, "rotation": 2,
    "rate limit": 2, "throttle": 2, "concurrent": 3, "async": 2,
    "websocket": 3, "real-time": 3, "streaming": 2,
    "encryption": 3, "signing": 2, "hash": 1,
    "migration": 2, "schema change": 2, "index": 1,
    "cache": 2, "redis": 2, "celery": 2, "queue": 2,
    "graph": 3, "recursive": 3, "tree": 2,
    "auth": 2, "permission": 2, "role": 1, "acl": 2,
    "payment": 4, "stripe": 3, "webhook": 2,
    "search": 2, "full-text": 3, "elasticsearch": 4,
    "ml": 4, "embedding": 3, "vector": 3,
    "crud": 1, "rest": 1, "api": 1,
    "config": 0, "json": 0, "yaml": 0, "env": 0,
}

def _grade_contract_heuristic(contract: str) -> int:
    lower = contract.lower()
    raw = 0
    for keyword, weight in _COMPLEXITY_KEYWORDS.items():
        if keyword in lower:
            raw += weight
    # Base: 2 (every step has some complexity)
    grade = 2 + raw
    return max(1, min(10, grade))


# ── LLM grader (optional) ─────────────────────────────────────────────────────

def _grade_via_llm(contract: str, llm_fn) -> int:
    prompt = (
        "Rate the implementation complexity of this task on a scale of 1 to 10.\n"
        "1 = trivial config or data, 10 = novel algorithm or critical security path.\n"
        "Reply with a single integer and nothing else.\n\n"
        f"Task: {contract.strip()}"
    )
    try:
        response = llm_fn(prompt).strip()
        # Extract first integer from response
        m = re.search(r"\b([1-9]|10)\b", response)
        if m:
            return int(m.group(1))
    except Exception:
        pass
    return _grade_contract_heuristic(contract)


# ── ComplexityGrader ──────────────────────────────────────────────────────────

@dataclass
class GradeRecord:
    grade     : int
    step_type : str
    source    : str   # "code" | "contract_heuristic" | "contract_llm"


class ComplexityGrader:
    """
    Assign and track complexity grades for build steps.

    Parameters
    ----------
    llm_fn : optional callable(prompt) → str
        If provided, used for contract grading. A cheap 3B model is enough.
        If not provided, heuristic grading is used.
    """

    def __init__(self, llm_fn=None) -> None:
        self._static  = _StaticGrader()
        self._llm_fn  = llm_fn
        self._history : list[GradeRecord] = []
        self._by_type : dict[str, list[int]] = defaultdict(list)

    # ── Grade ──────────────────────────────────────────────────────────────────

    def grade_code(self, source: str, step_type: str = "") -> int:
        """
        Grade a generated code block via static analysis.
        Records the grade for future prediction.
        """
        grade = self._static.grade(source)
        self._record(grade, step_type, "code")
        return grade

    def grade_contract(self, contract: str, step_type: str = "", use_llm: bool = False) -> int:
        """
        Grade a contract (before code exists).
        Uses LLM if llm_fn was provided and use_llm=True, otherwise heuristics.
        Records the grade for future prediction.
        """
        if use_llm and self._llm_fn:
            grade = _grade_via_llm(contract, self._llm_fn)
            source = "contract_llm"
        else:
            grade = _grade_contract_heuristic(contract)
            source = "contract_heuristic"
        self._record(grade, step_type, source)
        return grade

    # ── Predict ────────────────────────────────────────────────────────────────

    def predict(self, step_type: str) -> Optional[int]:
        """
        Predict the grade for an upcoming step of step_type,
        based on past grades for the same type.

        Arko's ±1 observation: grades cluster tightly within a step_type,
        so the mean of past grades is a reliable predictor.

        Returns None if no history exists for step_type.
        """
        history = self._by_type.get(step_type)
        if not history:
            return None
        return round(statistics.mean(history))

    def predict_or_grade(self, contract: str, step_type: str = "") -> int:
        """
        Return a predicted grade if history exists, otherwise grade the contract.
        This is the preferred path for the broker: fast when history is available,
        accurate when it isn't.
        """
        predicted = self.predict(step_type)
        if predicted is not None:
            return predicted
        return self.grade_contract(contract, step_type)

    # ── Heat and tier helpers ──────────────────────────────────────────────────

    @staticmethod
    def heat(grade: int) -> float:
        """Map a grade to a complexity heat value in (0,1)."""
        return _GRADE_HEAT[_band(grade)]

    @staticmethod
    def model_tier(grade: int) -> str:
        """
        Map a grade to a model tier label.
        The broker uses this to pick which Ollama model to call.
        """
        return _GRADE_TIER[_band(grade)]

    @staticmethod
    def max_parallel(grade: int) -> int:
        """
        Suggested maximum parallel peers for a step of this grade.
        Low complexity → pack many; high complexity → one or two.

        Estimates based on Billo Tech dual-GPU topology:
          small  (14B, 5060 Ti 16 GB):  4 slots × 1.5 GB KV ≈ 15 GB total
          medium (22B, 5060 Ti 16 GB):  2 slots × 1.5 GB KV ≈ 15.4 GB total
          large  (32B, Arc B70 32 GB):  1 slot  × 6.0 GB KV ≈ 25 GB total
        Actual admission is VRAM-gated per Broker; these are soft caps.
        """
        tier = _GRADE_TIER[_band(grade)]
        return {"small": 4, "medium": 2, "large": 1}[tier]

    @staticmethod
    def kv_cache_gb(grade: int) -> float:
        """
        Suggested KV cache budget in GB for a step of this grade.
        Higher grades need longer contexts and more VRAM headroom.

        Conservative defaults for Billo Tech topology — override at Broker
        init if the actual context window differs.
        """
        tier = _GRADE_TIER[_band(grade)]
        return {"small": 1.5, "medium": 2.0, "large": 6.0}[tier]

    # ── Stats ──────────────────────────────────────────────────────────────────

    def distribution(self) -> dict[str, dict]:
        """
        Return grade distribution per step_type.
        Useful for calibrating the blueprint's complexity map.
        """
        result = {}
        for step_type, grades in self._by_type.items():
            result[step_type] = {
                "count"  : len(grades),
                "mean"   : round(statistics.mean(grades), 2),
                "stdev"  : round(statistics.stdev(grades), 2) if len(grades) > 1 else 0.0,
                "min"    : min(grades),
                "max"    : max(grades),
                "grades" : grades[-10:],   # last 10 for the caller to inspect
            }
        return result

    def gradient(self) -> list[tuple[str, float, str]]:
        """
        Return (step_type, heat, model_tier) for all known step_types,
        sorted by heat descending. This is the complexity gradient the
        broker uses to route jobs.
        """
        result = []
        for step_type in self._by_type:
            pred = self.predict(step_type)
            if pred is not None:
                result.append((step_type, self.heat(pred), self.model_tier(pred)))
        result.sort(key=lambda x: x[1], reverse=True)
        return result

    # ── Internal ───────────────────────────────────────────────────────────────

    def _record(self, grade: int, step_type: str, source: str) -> None:
        self._history.append(GradeRecord(grade=grade, step_type=step_type, source=source))
        if step_type:
            self._by_type[step_type].append(grade)
