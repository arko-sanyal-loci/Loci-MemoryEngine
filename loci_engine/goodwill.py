"""goodwill.py — B6 reinforcement layer: method-trust ledger and root-cause
restoration protocol.

This module is the public interface described throughout ethics.py and
aethel_council.py.  The underlying math lives in
``unified_core.NonOffsettingGoodwillLedger``; this module exposes a
method-keyed registry on top of it plus the three entry points that the
rest of the engine references:

``get_method_trust(method_id)``
    Return the current active v_good for a method (0.0 … V_GOOD_CEILING).

``register_method_version(method_id, description, current_day)``
    Record a new or updated method so its trust can be tracked from first
    use.  Idempotent: calling again for the same method_id does not reset
    its ledger.

``record_root_cause_and_restore(method_id, root_cause_category,
                                 narrative, current_day)``
    The correct resolution path after a negative outcome on a method.
    Per the design note in ethics.py::KNOWN_OPEN_GAPS, harm events stay on
    the ledger unaltered; growth propagates FORWARD as a fresh
    ``helped_outcome`` event for the same method.  The root cause
    (comms/transparency/competence gap) is recorded alongside so the ledger
    can distinguish "first offence with an identified lesson" from "pattern
    with no learning."

**Key invariant (from unified_core):** goodwill cannot offset negative
execution valence.  ``NonOffsettingGoodwillLedger.assert_non_offsetting_
clearance`` enforces ``bypassed_by_goodwill: False`` unconditionally.  This
module does not change that.

**B6 schema migration note (from ethics.py::KNOWN_OPEN_GAPS):** The
2-bit guidance_vector / 1-bit autonomy_lock field packing described in the
B6 spec requires a schema migration that has been explicitly deferred.  The
trust model here is complete and correct for the current schema; the packing
optimisation is a future step once the migration lands.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from loci_engine.unified_core import NonOffsettingGoodwillLedger, validate_goodwill_input
from loci_engine.unified_core import GoodwillEvent as _GoodwillEvent

GoodwillEvent = _GoodwillEvent  # Public compatibility re-export

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Root-cause categories that resolve_root_cause_and_restore accepts.
#: Naming them here (rather than accepting free text) keeps the ledger
#: machine-readable and mirrors the user's own framing: "comms gap",
#: "transparency gap", "competence gap" are distinct resolution paths.
KNOWN_ROOT_CAUSE_CATEGORIES = frozenset({
    "comms_gap",          # the message was unclear, context was missing
    "transparency_gap",   # the method hid something that mattered
    "competence_gap",     # the method lacked skill / knowledge for the case
    "tool_limitation",    # an external tool or environment caused the failure
    "unknown",            # genuinely unclear — still triggers restoration
})

#: v_good ceiling (mirrors NonOffsettingGoodwillLedger.V_GOOD_CEILING)
METHOD_TRUST_CEILING: float = NonOffsettingGoodwillLedger.V_GOOD_CEILING


# ---------------------------------------------------------------------------
# Internal dataclasses
# ---------------------------------------------------------------------------

@dataclass
class MethodRecord:
    """Everything the ledger knows about one method_id."""
    method_id: str
    description: str
    registered_at: float
    ledger: NonOffsettingGoodwillLedger = field(default_factory=NonOffsettingGoodwillLedger)
    versions: List[Dict] = field(default_factory=list)
    root_cause_events: List[Dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Module-level registry
# ---------------------------------------------------------------------------

#: Global registry — one MethodRecord per method_id.  Process-scoped; a
#: persistent store would wrap this dict with a DB backend (deferred).
_REGISTRY: Dict[str, MethodRecord] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def register_method_version(
    method_id: str,
    description: str = "",
    current_day: Optional[float] = None,
) -> Dict:
    """Register a method (or record a new version of an existing one).

    Idempotent: a second call for the same ``method_id`` does not reset the
    trust ledger — it appends a new version record and updates the
    description.  This matches the aethel_council.py docstring note that
    ``register_method_version``/``current_best_method`` versions METHODS, not
    facts, and that this module "does not version facts or methods itself."

    Returns a summary dict for callers that want to log or assert.
    """
    day = current_day if current_day is not None else time.time() / 86400.0
    _, day, _, _ = validate_goodwill_input(1.0, day)
    if method_id not in _REGISTRY:
        _REGISTRY[method_id] = MethodRecord(
            method_id=method_id,
            description=description,
            registered_at=day,
        )
    else:
        _REGISTRY[method_id].description = description

    version_entry = {
        "method_id": method_id,
        "description": description,
        "registered_at": day,
        "version_index": len(_REGISTRY[method_id].versions),
    }
    _REGISTRY[method_id].versions.append(version_entry)
    return version_entry


def record_helped_outcome(
    method_id: str,
    delta: float = 1.0,
    current_day: Optional[float] = None,
    weight: float = 1.0,
    is_formative: bool = False,
) -> Dict:
    """Record a positive outcome for a method — increments its trust ledger.

    ``delta`` is the goodwill increment (must be > 0; silently ignored if
    not).  ``is_formative`` marks the event as permanent (never decays);
    transient events decay with τ = 45 days.

    Auto-registers the method with an empty description if not yet known,
    so callers do not have to gate on registration.
    """
    day = current_day if current_day is not None else time.time() / 86400.0
    delta, day, weight, is_formative = validate_goodwill_input(delta, day, weight, is_formative)
    if method_id not in _REGISTRY:
        register_method_version(method_id, description="", current_day=day)
    _REGISTRY[method_id].ledger.record_goodwill(
        delta=delta, current_day=day, weight=weight, is_formative=is_formative
    )
    return {
        "method_id": method_id,
        "delta": delta,
        "is_formative": is_formative,
        "current_day": day,
    }


def get_method_trust(
    method_id: str,
    current_day: Optional[float] = None,
) -> float:
    """Return the active v_good for ``method_id`` (0.0 … METHOD_TRUST_CEILING).

    Returns 0.0 for unknown methods — an unregistered method has earned no
    trust and no distrust, matching the A1/A2 floor behaviour documented in
    ethics.py::KNOWN_OPEN_GAPS['method_outcome_negative_evidence_floors_at_alpha'].
    """
    day = current_day if current_day is not None else time.time() / 86400.0
    _, day, _, _ = validate_goodwill_input(1.0, day)
    if method_id not in _REGISTRY:
        return 0.0
    return _REGISTRY[method_id].ledger.compute_active_v_good(day)


def record_root_cause_and_restore(
    method_id: str,
    root_cause_category: str,
    narrative: str = "",
    current_day: Optional[float] = None,
    restoration_delta: float = 0.5,
) -> Dict:
    """The designated resolution path after a negative outcome on a method.

    Per the design note in ethics.py::KNOWN_OPEN_GAPS: harm events stay on
    the ledger unaltered; this call propagates growth FORWARD as a fresh
    ``helped_outcome`` event for the same method (with ``restoration_delta``)
    rather than revising or erasing the harm event.  The root-cause record is
    stored separately so the ledger can distinguish first-offence-with-lesson
    from pattern-with-no-learning.

    ``root_cause_category`` must be one of ``KNOWN_ROOT_CAUSE_CATEGORIES``.
    Unknown categories are accepted with a warning key in the return dict
    (non-fatal — the narrative may still be valuable even without a category
    match).
    """
    day = current_day if current_day is not None else time.time() / 86400.0
    restoration_delta, day, _, _ = validate_goodwill_input(restoration_delta, day)
    if method_id not in _REGISTRY:
        register_method_version(method_id, description="", current_day=day)

    warn: Optional[str] = None
    if root_cause_category not in KNOWN_ROOT_CAUSE_CATEGORIES:
        warn = (
            f"root_cause_category {root_cause_category!r} not in "
            f"KNOWN_ROOT_CAUSE_CATEGORIES — recorded as-is, but "
            f"consider using one of: {sorted(KNOWN_ROOT_CAUSE_CATEGORIES)}"
        )

    event = {
        "method_id": method_id,
        "root_cause_category": root_cause_category,
        "narrative": narrative,
        "t_j": day,
        "restoration_delta": restoration_delta,
    }
    _REGISTRY[method_id].root_cause_events.append(event)

    # Forward-only restoration: a fresh positive event, not a correction to
    # the harm event.  Uses transient (not formative) goodwill so the trust
    # rebuilds gradually and does not leapfrog the harm record.
    _REGISTRY[method_id].ledger.record_goodwill(
        delta=restoration_delta,
        current_day=day,
        weight=1.0,
        is_formative=False,
    )
    result = {
        "method_id": method_id,
        "root_cause_recorded": root_cause_category,
        "narrative": narrative,
        "restoration_delta": restoration_delta,
        "current_day": day,
        "v_good_after": get_method_trust(method_id, day),
    }
    if warn:
        result["warning"] = warn
    return result


def method_summary(method_id: str, current_day: Optional[float] = None) -> Dict:
    """Full status for one method — useful for diagnostics and council input."""
    day = current_day if current_day is not None else time.time() / 86400.0
    _, day, _, _ = validate_goodwill_input(1.0, day)
    if method_id not in _REGISTRY:
        return {"method_id": method_id, "registered": False, "v_good": 0.0}
    rec = _REGISTRY[method_id]
    return {
        "method_id": method_id,
        "registered": True,
        "description": rec.description,
        "registered_at": rec.registered_at,
        "version_count": len(rec.versions),
        "root_cause_events": len(rec.root_cause_events),
        "v_good": get_method_trust(method_id, day),
        "trust_ceiling": METHOD_TRUST_CEILING,
        "bypassed_by_goodwill": False,  # invariant, always False
    }


def list_known_methods() -> List[str]:
    """Return all registered method_ids, sorted."""
    return sorted(_REGISTRY.keys())
