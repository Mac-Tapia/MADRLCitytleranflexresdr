"""Tests for best model selection logic (hypervolume of the axis means, SPEC-015 D-M3-28)."""
import pytest


def _make_evaluation():
    return {
        'algorithms': {
            'HAPPO': {'hypervolume_of_means': 0.50, 'hypervolume_bootstrap_se': 0.02, 'n_seeds': 3},
            'MATD3': {'hypervolume_of_means': 0.55, 'hypervolume_bootstrap_se': 0.005, 'n_seeds': 3},
            'MAAC': {'hypervolume_of_means': 0.40, 'hypervolume_bootstrap_se': 0.03, 'n_seeds': 3},
        },
        'campaign_complete': True,
    }


def test_selection_rule_deterministic():
    from uc3m.application.evaluation.model_selection import select_best_model
    ev = _make_evaluation()
    result1 = select_best_model(ev)
    result2 = select_best_model(ev)
    assert result1['best_algorithm'] == result2['best_algorithm']
    assert result1['best_algorithm'] == 'MATD3'


def test_selection_tiebreak_by_bootstrap_standard_error():
    from uc3m.application.evaluation.model_selection import select_best_model
    ev = _make_evaluation()
    ev['algorithms']['HAPPO']['hypervolume_of_means'] = 0.55
    result = select_best_model(ev)
    assert result['best_algorithm'] == 'MATD3'


def test_selection_rejects_incomplete_campaign():
    from uc3m.application.evaluation.model_selection import select_best_model
    ev = _make_evaluation()
    ev['campaign_complete'] = False
    with pytest.raises(ValueError, match='incomplete'):
        select_best_model(ev)


def test_a_descriptive_winner_is_selected_without_superiority():
    from uc3m.application.evaluation.model_selection import select_best_model
    result = select_best_model(_make_evaluation())
    assert result['winner'] == 'MATD3' and result['winner_basis'] == 'descriptive_hypervolume'
    assert result['superiority_claim'] is False
    assert result['claim'] == 'seleccionado para despliegue, sin superioridad estadística'
