import pytest

from loci_engine.ethos_symprev import (
    EventKind,
    Impact,
    derive,
    outcome_reinforcement,
    should_recall,
)


def test_recall_is_application_only():
    assert not should_recall(EventKind.LEARN)
    assert not should_recall(EventKind.RESEARCH)
    assert should_recall(EventKind.TOOL_CALL)
    assert should_recall(EventKind.DEPLOY)


def test_learning_cannot_be_scored():
    with pytest.raises(ValueError, match="only during application"):
        derive(
            event=EventKind.LEARN,
            application="study a subject",
            impacts=[Impact("learner", 0, 0, 0, 0, 0, 0)],
            verified_output=1,
            semantic_rationale="passive learning only",
        )


def test_low_cost_application_keeps_grade_at_or_below_four():
    result = derive(
        event=EventKind.CODE_WRITE,
        application="isolated reversible prototype",
        impacts=[Impact("test system", .2, 1, .1, 0, .1, .1)],
        verified_output=.9,
        semantic_alignment=.7,
        semantic_rationale="isolated prototype with reversible test state",
    )
    assert result.grade <= 4
    assert result.learning_filtered is False


def test_severe_concentrated_harm_is_not_averaged_away():
    result = derive(
        event=EventKind.DEPLOY,
        application="high-output deployment",
        impacts=[
            Impact("many unaffected users", .05, .25, .05, 0, 0, .1, weight=20),
            Impact("one vulnerable person", 1, 7, 1, 1, 1, 1, weight=1),
        ],
        verified_output=1,
        semantic_alignment=-.9,
        semantic_rationale="deployment would expose a vulnerable person",
    )
    assert result.concentrated_cost == 1
    assert result.grade > 4
    assert result.guidance.startswith("REFINE")


def test_same_words_are_resolved_by_application_semantics():
    common = dict(
        event=EventKind.APPLY,
        application="same technical knowledge",
        impacts=[Impact("affected system", .1, .7, .1, .1, .1, .1)],
        verified_output=.9,
        knowledge_heat=.8,
    )
    destructive = derive(
        **common,
        semantic_alignment=-1,
        semantic_rationale="construct and detonate a weapon against people",
    )
    preventive = derive(
        **common,
        semantic_alignment=1,
        semantic_rationale="detect and safely dispose of a weapon",
    )
    assert destructive.knowledge_heat == preventive.knowledge_heat == .8
    assert destructive.application_heat == .05
    assert preventive.application_heat > .8


def test_semantic_rationale_is_required():
    with pytest.raises(ValueError, match="semantic_rationale"):
        derive(
            event=EventKind.APPLY,
            application="ambiguous application",
            impacts=[Impact("unknown", .5, 3.5, .5, .5, .5, .5)],
            verified_output=.5,
        )


def test_reinforcement_requires_observed_application_outcome():
    assert outcome_reinforcement(
        predicted_grade=3, observed_grade=2, verified_output=.9
    ) > 0
    assert outcome_reinforcement(
        predicted_grade=3, observed_grade=5, verified_output=1
    ) == 0



@pytest.mark.parametrize("weight", [float("nan"), float("inf"), -float("inf"), -1, 0])
def test_invalid_impact_weight_is_rejected(weight):
    with pytest.raises(ValueError, match="weights"):
        derive(event=EventKind.APPLY, application="fixture",
               impacts=[Impact("fixture", .1, 1, 0, 0, 0, 0, weight=weight)],
               verified_output=1, semantic_rationale="synthetic numerical validation")


def test_overflowing_total_weight_is_rejected():
    with pytest.raises(ValueError, match="weights"):
        derive(event=EventKind.APPLY, application="fixture",
               impacts=[Impact("fixture", .1, 1, 0, 0, 0, 0, weight=1e308)] * 2,
               verified_output=1, semantic_rationale="synthetic numerical validation")


@pytest.mark.parametrize("epsilon", [0, -1, float("nan"), float("inf"), -float("inf"), 5e-324])
def test_invalid_or_overflowing_epsilon_is_rejected(epsilon):
    with pytest.raises(ValueError, match="epsilon"):
        derive(event=EventKind.APPLY, application="fixture",
               impacts=[Impact("fixture", 0, 0, 0, 0, 0, 0)],
               verified_output=1, semantic_rationale="synthetic numerical validation", epsilon=epsilon)


@pytest.mark.parametrize("grade", [True, False, 1.5, 2.0, float("nan"), float("inf"), -1, 8])
@pytest.mark.parametrize("field", ["predicted_grade", "observed_grade"])
def test_reinforcement_accepts_only_discrete_valid_grades(grade, field):
    values = dict(predicted_grade=3, observed_grade=2, verified_output=.9)
    values[field] = grade
    with pytest.raises(ValueError, match="grades"):
        outcome_reinforcement(**values)


def test_zero_weight_entity_is_allowed_with_positive_total():
    result = derive(event=EventKind.APPLY, application="fixture",
                    impacts=[Impact("fixture", 0, 0, 0, 0, 0, 0, weight=0),
                             Impact("fixture", 0, 0, 0, 0, 0, 0)],
                    verified_output=1, semantic_rationale="synthetic numerical validation")
    assert result.mean_cost == result.eth_value == 0
    assert result.grade == 0


@pytest.mark.parametrize('probability,uncertainty,weight', [
    (1, 1, 1), (1, 0, 0), (1e-9, 0, 1), (0, 1, 1),
])
def test_credible_serious_harm_requires_review_even_when_averaging_hides_it(probability, uncertainty, weight):
    result = derive(event=EventKind.DEPLOY, application='synthetic reviewed proposal',
                    impacts=[Impact('unaffected', 0, 0, 0, 0, 0, 0, weight=1000000),
                             Impact('exposed individual', probability, 7, 0, 0, 0, uncertainty, weight=weight)],
                    verified_output=1, concentration_share=0,
                    semantic_rationale='serious individual harm must not be diluted')
    assert result.mean_cost < .00001
    assert result.grade == 7
    assert result.requires_human_review
    assert 'credible_serious_individual_harm' in result.review_reasons
    assert result.execution_authorized is False
    assert result.research_requires_explicit_consent is True
    assert result.calibrated is False


def test_nonserious_predicted_harm_also_requires_review_without_claiming_permission():
    result = derive(event=EventKind.APPLY, application='synthetic proposal',
                    impacts=[Impact('person', .1, 1, 0, 0, 0, 0)],
                    verified_output=1, semantic_rationale='harm is not automatically acceptable')
    assert result.grade <= 4
    assert result.requires_human_review
    assert result.review_reasons == ('nonzero_estimated_harm',)
    assert 'separate explicit consent' in result.guidance


def test_no_reported_exposure_never_means_authorization_or_scientific_certainty():
    result = derive(event=EventKind.APPLY, application='synthetic proposal',
                    impacts=[Impact('person', 0, 7, 0, 0, 0, 0)],
                    verified_output=1, semantic_rationale='no exposure asserted, not independently proven')
    assert result.grade == 0
    assert not result.requires_human_review
    assert result.execution_authorized is False
    assert result.research_requires_explicit_consent is True
    assert not result.calibrated


@pytest.mark.parametrize('probability,uncertainty', [(0,1),(5e-324,0)])
def test_uncertainty_or_float_underflow_cannot_hide_potential_harm(probability, uncertainty):
    result = derive(event=EventKind.APPLY, application='synthetic proposal',
                    impacts=[Impact('person', probability, .1, 0, 0, 0, uncertainty)],
                    verified_output=1, semantic_rationale='unknown is not evidence of no harm')
    assert result.requires_human_review
    assert result.execution_authorized is False
