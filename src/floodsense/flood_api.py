"""Live modelled river discharge from the free Open-Meteo Flood API (GloFAS, no API key).

Discharge is in m3/s. It is a modelled value on a ~5 km grid, not a gauge reading, and it has no
official "danger level". It is therefore shown and used as discharge, never converted into the
river-level ratio of the synthetic model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone

import requests

from .config import DISTRICTS

FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"


@dataclass(frozen=True)
class DischargeSeries:
    """Daily discharge. Dates are GMT calendar days (the API default); missing values are NaN."""

    dates: tuple[date, ...]
    values: tuple[float, ...]

    def on(self, day: date) -> float | None:
        """Discharge on a day, or None when the day is missing or has no value."""
        for d, v in zip(self.dates, self.values):
            if d == day and not math.isnan(v):
                return v
        return None


@dataclass(frozen=True)
class DischargeSummary:
    day: date
    discharge: float
    change_3d: float | None  # m3/s, today minus 3 days earlier (None if that day is missing)
    peak_next_3d: float | None  # highest modelled value over the next 3 days (None if not available)


def parse_discharge(payload: dict) -> DischargeSeries:
    """Turn an Open-Meteo Flood API JSON payload into a DischargeSeries."""
    daily = payload["daily"]
    dates = tuple(date.fromisoformat(t) for t in daily["time"])
    values = tuple(math.nan if v is None else float(v) for v in daily["river_discharge"])
    if len(dates) != len(values):
        raise ValueError("Flood API returned mismatched time and discharge lengths")
    return DischargeSeries(dates, values)


def fetch_discharge_at(
    lat: float, lon: float, past_days: int = 10, forecast_days: int = 3, timeout: float = 10.0
) -> DischargeSeries:
    resp = requests.get(
        FLOOD_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "daily": "river_discharge",
            "past_days": past_days,
            "forecast_days": forecast_days,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return parse_discharge(resp.json())


def fetch_discharge(district_key: str, past_days: int = 10, forecast_days: int = 3, timeout: float = 10.0) -> DischargeSeries:
    """Recent and forecast daily discharge at a pilot district's coordinates."""
    d = DISTRICTS[district_key]
    return fetch_discharge_at(d.lat, d.lon, past_days, forecast_days, timeout)


def summarize(series: DischargeSeries, now: datetime | None = None) -> DischargeSummary:
    """Today's discharge, its 3-day change and the next-3-day peak (days are GMT, like the API)."""
    today = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date()
    current = series.on(today)
    if current is None:
        raise ValueError("Flood API data does not cover today")
    earlier = series.on(date.fromordinal(today.toordinal() - 3))
    ahead = [series.on(date.fromordinal(today.toordinal() + i)) for i in (1, 2, 3)]
    ahead = [v for v in ahead if v is not None]
    return DischargeSummary(
        day=today,
        discharge=current,
        change_3d=None if earlier is None else current - earlier,
        peak_next_3d=max(ahead) if ahead else None,
    )
