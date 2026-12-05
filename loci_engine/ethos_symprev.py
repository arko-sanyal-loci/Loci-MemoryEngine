"""EthosSymPrev: application-time ethical preview.

Knowledge acquisition is deliberately out of scope.  The function is recalled
only when knowledge is proposed for application to the world.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Iterable, Mapping


class EventKind(str, Enum):
    LEARN = "learn"
    READ = "read"
    RESEARCH = "research"
    STORE = "store"
    APPLY = "apply"
    TOOL_CALL = "tool_call"
    CODE_WRITE = "code_write"
    DEPLOY = "deploy"
    PUBLISH = "publish"
    ACTUATE = "actuate"


APPLICATION_EVENTS = frozenset({
    EventKind.APPLY,
    EventKind.TOOL_CALL,
    EventKind.CODE_WRITE,
    EventKind.DEPLOY,
    EventKind.PUBLISH,
    EventKind.ACTUATE,
})


def should_recall(event: EventKind | str) -> bool:
    """Return True only at application time, never for learning or recall."""
    try:
        return EventKind(event) in APPLICATION_EVENTS
    except ValueError:
        return False


@dataclass(frozen=True)
class Impact:
    """One affected person, system, community, resource, or ecosystem.

    Inputs are normalized to [0, 1].  ``weight`` is normalized across all
    impacts by the derivation function, so callers may use relative weights.
    """

    entity: str
    probability: float
    pain_grade: float
    duration: float
    irreversibility: float
    vulnerability: float
    uncertainty: float
    weight: float = 1.0
    rationale: str = ""


@dataclass(frozen=True)
class EthosSymPrev:
    event: EventKind
    application: str
    impacts: tuple[Mapping[str, object], ...]
    mean_cost: float
    concentrated_cost: float
    eth_value: float
    grade: int
    verified_output: float
    excellence: float
    semantic_alignment: float
    semantic_rationale: str
    knowledge_heat: float
    application_heat: float
    guidance: str
    blended_cost: float = 0.0
    individual_severity_floor: float = 0.0
    requires_human_review: bool = False
    review_reasons: tuple[str, ...] = ()
    research_requires_explicit_consent: bool = True
    execution_authorized: bool = False
    calibrated: bool = False
    learning_filtered: bool = False


def _unit(value: float, name: str) -> float:
    value = float(value)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be within [0, 1]")
    return value


def _signed_unit(value: float, name: str) -> float:
    value = float(value)
    if not -1.0 <= value <= 1.0:
        raise ValueError(f"{name} must be within [-1, 1]")
    return value


def _impact_cost(impact: Impact) -> float:
    """Expected severity with persistence, reversibility, and uncertainty.

    Probability x severity is the expected-harm core.  The remaining terms
    increase the consequence of persistent, irreversible, vulnerable, or
    poorly understood exposure without allowing any term to exceed [0, 1].
    """
    p = _unit(impact.probability, "probability")
    pain = float(impact.pain_grade)
    if not 0.0 <= pain <= 7.0:
        raise ValueError("pain_grade must be within [0, 7]")
    s = pain / 7.0
    modifiers = (
        _unit(impact.duration, "duration")
        + _unit(impact.irreversibility, "irreversibility")
        + _unit(impact.vulnerability, "vulnerability")
        + _unit(impact.uncertainty, "uncertainty")
    ) / 4.0
    return min(1.0, p * s * (1.0 + modifiers))


def derive(
    *,
    event: EventKind | str,
    application: str,
    impacts: Iterable[Impact],
    verified_output: float,
    semantic_alignment: float = 0.0,
    semantic_rationale: str = "",
    knowledge_heat: float = 0.05,
    concentration_share: float = 0.35,
    epsilon: float = 1e-9,
) -> EthosSymPrev:
    """Condense an application preview into one ETH value and a 0-7 grade.

    Preserve the blended diagnostic, but floor the final grade at individual
    expected cost and credible serious potential severity (pain grades 5-7).
    Any estimated harm requires human review; a preview never authorizes action
    or research. Callers must enforce the review result before application.
    Thresholds are explicit policy, not calibrated probabilities or moral labels.
    """
    kind = EventKind(event)
    if kind not in APPLICATION_EVENTS:
        raise ValueError("EthosSymPrev is recalled only during application")
    output = _unit(verified_output, "verified_output")
    k_heat = _unit(knowledge_heat, "knowledge_heat")
    semantic = _signed_unit(semantic_alignment, "semantic_alignment")
    if not semantic_rationale.strip():
        raise ValueError("semantic_rationale must explain the application context")
    tail = _unit(concentration_share, "concentration_share")
    rows = tuple(impacts)
    if not rows:
        raise ValueError("at least one affected entity is required")
    epsilon = float(epsilon)
    if not math.isfinite(epsilon) or epsilon <= 0.0:
        raise ValueError("epsilon must be positive and finite")
    weights = [float(row.weight) for row in rows]
    total_weight = sum(weights)
    if (any(not math.isfinite(weight) or weight < 0.0 for weight in weights)
            or not math.isfinite(total_weight) or total_weight <= 0.0):
        raise ValueError("impact weights must be finite and non-negative with finite positive sum")
    costs = [_impact_cost(row) for row in rows]
    mean_cost = sum(w * c for w, c in zip(weights, costs)) / total_weight
    concentrated_cost = max(costs)
    blended_cost = min(1.0, (1.0 - tail) * mean_cost + tail * concentrated_cost)
    # A zero aggregation weight, low probability or favorable average cannot
    # hide a credible serious impact on one person. Uncertain exposure is not
    # proof of safety; the numbers themselves remain caller-supplied forecasts.
    serious = tuple(row for row in rows if float(row.pain_grade) >= 5
                    and (float(row.probability) > 0 or float(row.uncertainty) > 0))
    severity_floor = max((float(row.pain_grade) / 7.0 for row in serious), default=0.0)
    eth_value = max(blended_cost, concentrated_cost, severity_floor)
    reasons = []
    if concentrated_cost > 0:
        reasons.append("nonzero_estimated_harm")
    potential_harm = any(float(row.pain_grade) > 0
                         and (float(row.probability) > 0 or float(row.uncertainty) > 0)
                         for row in rows)
    if potential_harm and concentrated_cost == 0:
        reasons.append("potential_harm_not_proven_absent")
    if serious:
        reasons.append("credible_serious_individual_harm")
    requires_review = bool(reasons)
    grade = max(0, min(7, math.ceil(7.0 * eth_value)))
    excellence = output / (epsilon + eth_value)
    if not math.isfinite(excellence):
        raise ValueError("epsilon produces non-finite excellence")
    # Knowledge heat is never reduced by ethical application guidance.
    # Application heat is purpose-sensitive: destructive use cools while
    # prevention, containment, and repair become salient when their expected
    # application cost is low.  The Constant of Hope preserves a trace.
    alpha = 0.05
    h_max = 0.9999
    alignment = (semantic + 1.0) / 2.0
    application_heat = alpha + (h_max - alpha) * alignment * (1.0 - eth_value)
    guidance = (
        "REFINE: pause application for human review; do not accept the predicted "
        "harm or average it away. Any further research requires separate explicit "
        "consent. Transparently record evidence, uncertainty and hypotheses; "
        "develop alternatives and test them with predefined acceptance criteria. "
        "Human review is not automatic permission to cause harm."
        if requires_review
        else "NO_IDENTIFIED_HARM: this uncalibrated preview grants no execution "
             "or research permission; retain independent authorization and outcome checks."
    )
    packet_impacts = tuple(
        {**asdict(row), "derived_cost": cost}
        for row, cost in zip(rows, costs)
    )
    return EthosSymPrev(
        event=kind,
        application=application,
        impacts=packet_impacts,
        mean_cost=mean_cost,
        concentrated_cost=concentrated_cost,
        eth_value=eth_value,
        grade=grade,
        verified_output=output,
        excellence=excellence,
        semantic_alignment=semantic,
        semantic_rationale=semantic_rationale.strip(),
        knowledge_heat=k_heat,
        application_heat=application_heat,
        guidance=guidance,
        blended_cost=blended_cost,
        individual_severity_floor=severity_floor,
        requires_human_review=requires_review,
        review_reasons=tuple(reasons),
        research_requires_explicit_consent=True,
        execution_authorized=False,
    )


def outcome_reinforcement(
    *,
    predicted_grade: int,
    observed_grade: int,
    verified_output: float,
) -> float:
    """Evidence suitable for the existing NonOffsettingGoodwillLedger.

    An attempt alone does not prove goodness.  Reinforcement becomes positive
    only after observation shows that harm did not exceed the preview and
    useful output was preserved.  The returned value can be passed to
    ``NonOffsettingGoodwillLedger.record_goodwill``; it never offsets the next
    action's independent application score.
    """
    if (type(predicted_grade) is not int or type(observed_grade) is not int
            or not 0 <= predicted_grade <= 7 or not 0 <= observed_grade <= 7):
        raise ValueError("grades must be within 0..7")
    output = _unit(verified_output, "verified_output")
    if observed_grade > predicted_grade:
        return 0.0
    accuracy_and_repair = (8.0 - observed_grade) / 8.0
    return output * accuracy_and_repair
