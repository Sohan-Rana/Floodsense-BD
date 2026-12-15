"""The real-data Sunamganj model must reproduce the numbers published in the README."""

from datetime import date, timedelta

import pytest

from floodsense import highflow


@pytest.fixture(scope="module")
def model():
    return highflow.train()


def test_threshold_is_p90_of_training_years(model):
    assert model.threshold == pytest.approx(1369.88, abs=0.01)


def test_test_period_metrics_match_readme(model):
    m = model.metrics
    assert m["positive_days"] == 119
    assert (m["model"].tp, m["model"].fp) == (108, 5)
    assert (m["persistence"].tp, m["persistence"].fp) == (105, 7)
    assert (m["crossings"], m["model_crossings_warned"], m["persistence_crossings_warned"]) == (7, 6, 0)
    assert m["average_precision_model"] == pytest.approx(0.938, abs=0.001)


def test_predict_latest_flags_a_rising_river(model):
    today = date(2026, 7, 10)
    days = [today - timedelta(days=i) for i in range(9, -1, -1)]
    rising = {d: 800.0 + 120 * i for i, d in enumerate(days)}
    heavy = {d: 60.0 for d in days}
    p = highflow.predict_latest(model, rising, heavy, today)
    assert p.warn and p.probability > 0.5

    calm_q = {d: 150.0 for d in days}
    calm_r = {d: 0.0 for d in days}
    assert not highflow.predict_latest(model, calm_q, calm_r, today).warn


def test_predict_latest_needs_a_week_of_data(model):
    today = date(2026, 7, 10)
    with pytest.raises(ValueError):
        highflow.predict_latest(model, {today: 100.0}, {today: 1.0}, today)
