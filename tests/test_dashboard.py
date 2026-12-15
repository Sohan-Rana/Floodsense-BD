"""Dashboard behaviour checks (run headless with Streamlit's AppTest)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from floodsense.open_meteo import WeatherInputs

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "streamlit_app.py"


@pytest.fixture
def app():
    testing = pytest.importorskip("streamlit.testing.v1")
    pytest.importorskip("streamlit_folium")
    import streamlit as st

    st.cache_data.clear()  # live weather is cached; each test patches its own fetcher
    return testing.AppTest.from_file(str(APP), default_timeout=60)


def alert_card(at) -> str:
    bodies = (element.proto.body for element in at.get("html"))
    return next(body for body in bodies if 'class="fs-alert"' in body)


def test_alert_card_follows_district_and_language(app):
    at = app.run()
    assert not at.exception
    assert "সুনামগঞ্জ" in alert_card(at)  # first district, Bangla by default

    at.pills(key="district").set_value("sylhet").run()
    assert "সিলেট" in alert_card(at)

    at.segmented_control(key="lang").set_value("English").run()
    card = alert_card(at)
    assert "Sylhet:" in card and "999" in card  # disclaimer stays visible


def test_alert_card_uses_risk_colour(app):
    at = app.run()
    assert "#16A34A" in alert_card(at)  # dry scenario: Low = green
    next(b for b in at.button if b.label == "Heavy rain").click().run()
    assert "#DC2626" in alert_card(at)  # High = red




def stat_cards(at) -> str:
    bodies = (element.proto.body for element in at.get("html"))
    return next(body for body in bodies if 'class="fs-stats"' in body)


def test_selected_district_shows_risk_and_probability_cards(app):
    at = app.run()
    assert "Low risk" in stat_cards(at) and "next 48 hours" in stat_cards(at)
    next(b for b in at.button if b.label == "Heavy rain").click().run()
    cards = stat_cards(at)
    assert "High risk" in cards and "#DC2626" in cards
    assert re.search(r'fs-stat-value">\d+%<', cards)

def test_summary_shows_only_levels_with_districts(app):
    at = app.run()  # dry scenario: every district is Low
    labels = [m.label for m in at.metric]
    assert [l for l in labels if "risk" in l] == [":green[●] Low risk"]
    assert "Exposed people (est.)" in labels

def test_live_mode_without_gauges_marks_rivers_estimated(app, monkeypatch):
    weather = WeatherInputs(rain_24h=5, rain_72h=12, rain_7d=30, forecast_rain_48h=10, soil_moisture=0.4)
    monkeypatch.setattr("floodsense.open_meteo.fetch_weather", lambda key, **kw: weather)
    at = app.run()
    at.segmented_control(key="mode").set_value("Live weather").run()
    assert not at.exception
    assert set(at.dataframe[0].value["River"]) == {"Est."}


def test_live_mode_gauge_reading_is_used(app, monkeypatch):
    weather = WeatherInputs(rain_24h=5, rain_72h=12, rain_7d=30, forecast_rain_48h=10, soil_moisture=0.4)
    monkeypatch.setattr("floodsense.open_meteo.fetch_weather", lambda key, **kw: weather)
    at = app.run()
    at.segmented_control(key="mode").set_value("Live weather").run()
    at.toggle(key="has_sunamganj").set_value(True).run()
    at.number_input(key="ratio_sunamganj").set_value(1.1).run()
    assert not at.exception
    table = at.dataframe[0].value.set_index("District")
    assert table.loc["Sunamganj", "River"] == "Gauge"
    assert table.loc["Sunamganj", "Risk"] == "High"  # a reading at or above danger level is always High
    assert table.loc["Sylhet", "River"] == "Est."


def test_live_weather_failure_is_shown_not_raised(app, monkeypatch):
    def fail(key, **kw):
        raise ConnectionError("offline")

    monkeypatch.setattr("floodsense.open_meteo.fetch_weather", fail)
    at = app.run()
    at.segmented_control(key="mode").set_value("Live weather").run()
    assert not at.exception
    assert any("unavailable" in w.value for w in at.warning)


def test_theme_keeps_accent_separate_from_risk_colours():
    config = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")

    def colour(name: str) -> str:
        return re.search(rf'^{name}\s*=\s*"(#[0-9A-Fa-f]{{6}})"', config, re.M).group(1).upper()

    risk = {colour("redColor"), colour("orangeColor"), colour("greenColor")}
    assert colour("primaryColor") not in risk


def _mock_live(monkeypatch):
    from datetime import date, timedelta

    from floodsense.flood_api import DischargeSeries

    weather = WeatherInputs(rain_24h=5, rain_72h=12, rain_7d=30, forecast_rain_48h=10, soil_moisture=0.4)
    monkeypatch.setattr("floodsense.open_meteo.fetch_weather", lambda key, **kw: weather)
    today = date.today()
    days = tuple(today + timedelta(days=i) for i in range(-10, 4))
    series = DischargeSeries(days, tuple(500.0 + 10 * i for i in range(len(days))))
    monkeypatch.setattr("floodsense.flood_api.fetch_discharge", lambda key, **kw: series)
    monkeypatch.setattr("floodsense.flood_api.fetch_discharge_at", lambda lat, lon, **kw: series)
    rain = {today + timedelta(days=i): 2.0 for i in range(-10, 1)}
    monkeypatch.setattr("floodsense.open_meteo.fetch_daily_rain_at", lambda lat, lon, **kw: rain)


def test_live_mode_shows_river_discharge_and_highflow(app, monkeypatch):
    _mock_live(monkeypatch)
    at = app.run()
    at.segmented_control(key="mode").set_value("Live weather").run()
    assert not at.exception
    assert not at.warning
    assert set(at.dataframe[0].value["River"]) == {"Est."}  # main table stays first
    discharge = at.dataframe[1].value
    assert len(discharge) == 6 and "Discharge today (m³/s)" in discharge.columns


def test_discharge_failure_is_shown_not_raised(app, monkeypatch):
    _mock_live(monkeypatch)

    def fail(key, **kw):
        raise ConnectionError("offline")

    monkeypatch.setattr("floodsense.flood_api.fetch_discharge", fail)
    at = app.run()
    at.segmented_control(key="mode").set_value("Live weather").run()
    assert not at.exception
    assert any("discharge is unavailable" in w.value for w in at.warning)


def test_manual_mode_does_not_call_live_apis_and_shows_sentinel(app, monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("network must not be used in manual mode")

    monkeypatch.setattr("floodsense.flood_api.fetch_discharge", boom)
    monkeypatch.setattr("floodsense.flood_api.fetch_discharge_at", boom)
    at = app.run()
    assert not at.exception
    assert at.toggle(key="s1_hide_outliers").value is True
