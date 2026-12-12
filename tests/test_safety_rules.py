from pathlib import Path

import pytest

from floodsense.config import SCENARIOS
from floodsense.model import train_model
from floodsense.predictor import predict
from floodsense.synthetic import generate_synthetic


@pytest.fixture(scope="module")
def model():
    return train_model(generate_synthetic(years=3, seed=3), seed=3)


def test_low_risk_shows_no_exposure(model):
    p = predict(model, "sunamganj", **SCENARIOS["dry spell"])
    assert p.level == "Low"
    assert (p.exposed_population, p.exposed_cropland_ha) == (0, 0)


def test_river_at_danger_level_is_high(model):
    p = predict(model, "sunamganj", 0, 0, 0, 0, river_level_ratio=1.0, soil_moisture=0.3)
    assert p.level == "High"
    assert p.exposed_population > 0


def test_estimated_river_level_does_not_force_high(model):
    # 7 days of 130 mm gives an estimated ratio just above 1.0.
    p = predict(model, "sylhet", 0, 0, 130, 0, soil_moisture=0.3)
    assert p.level != "High"


def test_dashboard_starts_dry_and_buttons_load_scenarios():
    testing = pytest.importorskip("streamlit.testing.v1")
    pytest.importorskip("streamlit_folium")
    app = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    at = testing.AppTest.from_file(str(app), default_timeout=60).run()
    assert not at.exception
    assert set(at.dataframe[0].value["Risk"]) == {"Low"}
    next(b for b in at.button if b.label == "Heavy rain").click().run()
    assert not at.exception
    assert set(at.dataframe[0].value["Risk"]) == {"High"}
