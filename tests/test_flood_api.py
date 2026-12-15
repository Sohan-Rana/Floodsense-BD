from datetime import date, datetime, timezone

import pytest

from floodsense import flood_api
from floodsense.flood_api import DischargeSeries, parse_discharge, summarize


def payload(days, values):
    return {"daily": {"time": [d.isoformat() for d in days], "river_discharge": values}}


def test_parse_discharge_handles_missing_values():
    s = parse_discharge(payload([date(2026, 7, 1), date(2026, 7, 2)], [100.0, None]))
    assert s.on(date(2026, 7, 1)) == 100.0
    assert s.on(date(2026, 7, 2)) is None  # null -> no value
    assert s.on(date(2026, 7, 3)) is None  # not covered


def test_parse_discharge_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        parse_discharge({"daily": {"time": ["2026-07-01"], "river_discharge": [1.0, 2.0]}})


def test_summarize_change_and_peak():
    days = [date(2026, 7, d) for d in range(1, 11)]
    values = [100, 110, 120, 130, 140, 150, 160, 170, 180, 190]
    s = DischargeSeries(tuple(days), tuple(float(v) for v in values))
    now = datetime(2026, 7, 7, 12, tzinfo=timezone.utc)
    out = summarize(s, now=now)
    assert out.discharge == 160.0
    assert out.change_3d == 30.0  # 160 - 130
    assert out.peak_next_3d == 190.0


def test_summarize_requires_today():
    s = DischargeSeries((date(2026, 7, 1),), (5.0,))
    with pytest.raises(ValueError):
        summarize(s, now=datetime(2026, 7, 9, tzinfo=timezone.utc))


def test_fetch_discharge_at_calls_flood_api(monkeypatch):
    seen = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return payload([date(2026, 7, 1)], [42.0])

    def fake_get(url, params=None, timeout=None):
        seen.update(url=url, params=params)
        return Resp()

    monkeypatch.setattr(flood_api.requests, "get", fake_get)
    s = flood_api.fetch_discharge_at(25.0, 91.0, past_days=5, forecast_days=2)
    assert seen["url"] == flood_api.FLOOD_URL
    assert seen["params"]["daily"] == "river_discharge"
    assert seen["params"]["past_days"] == 5 and seen["params"]["forecast_days"] == 2
    assert s.on(date(2026, 7, 1)) == 42.0
