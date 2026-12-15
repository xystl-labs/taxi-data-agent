import pytest

from taxi_data_agent.modeling import classification_metrics


def test_metrics_from_known_confusion_matrix():
    result = classification_metrics([(0, 0), (0, 1), (1, 1), (1, 1)])
    assert result["confusion_matrix"] == [[1, 1], [0, 2]]
    assert result["accuracy"] == 0.75
    assert result["per_class"]["Increasing"]["precision"] == pytest.approx(2 / 3)
    assert result["per_class"]["Increasing"]["recall"] == 1


def test_absent_class_and_empty_evaluation():
    assert classification_metrics([(0, 0)])["per_class"]["Increasing"]["f1"] == 0
    with pytest.raises(ValueError, match="No evaluation"):
        classification_metrics([])
