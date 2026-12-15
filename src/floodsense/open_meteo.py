"""Live rainfall inputs from the free Open-Meteo forecast API (no API key required)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import requests

from .config import DISTRICTS
from .features import estimate_soil_moisture

API_URL = "https://api.open-meteo.com/v1/forecast"
DHAKA = timezone(timedelta(hours=6))  # Bangladesh has no daylight saving time


@dataclass(frozen=True)
class WeatherInputs:
    rain_24h: float
    rain_72h: float
    rain_7d: float
    forecast_rain_48h: float
    soil_moisture: float


def summarize_hourly(precip: list[float | None], now_index: int) -> WeatherInputs:
    """Aggregate an hourly precipitation series (mm) around the current hour index."""
    p = np.array([0.0 if v is None else float(v) for v in precip])
    past = p[: now_index + 1]
    future = p[now_index + 1 : now_index + 49]

    def last(hours: int) -> float:
        return float(past[-hours:].sum())

    n_days = len(past) // 24
    daily = past[len(past) - n_days * 24 :].reshape(n_days, 24).sum(axis=1) if n_days else np.array([])
    return WeatherInputs(
        rain_24h=last(24),
        rain_72h=last(72),
        rain_7d=last(168),
        forecast_rain_48h=float(future.sum()),
        soil_moisture=estimate_soil_moisture(daily.tolist()),
    )


def fetch_daily_rain_at(
    lat: float, lon: float, past_days: int = 10, forecast_days: int = 1, timeout: float = 10.0
) -> dict[date, float]:
    """Daily precipitation sums (mm, Dhaka calendar days) for the recent past and the coming days."""
    resp = requests.get(
        API_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "daily": "precipitation_sum",
            "past_days": past_days,
            "forecast_days": forecast_days,
            "timezone": "Asia/Dhaka",
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    daily = resp.json()["daily"]
    return {
        date.fromisoformat(t): 0.0 if v is None else float(v)
        for t, v in zip(daily["time"], daily["precipitation_sum"])
    }


def fetch_weather(district_key: str, timeout: float = 10.0, now: datetime | None = None) -> WeatherInputs:
    """Fetch 7 past days + 3 forecast days of hourly rain for a pilot district."""
    d = DISTRICTS[district_key]
    resp = requests.get(
        API_URL,
        params={
            "latitude": d.lat,
            "longitude": d.lon,
            "hourly": "precipitation",
            "past_days": 7,
            "forecast_days": 3,
            "timezone": "Asia/Dhaka",
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    payload = resp.json()
    times = payload["hourly"]["time"]
    precip = payload["hourly"]["precipitation"]
    # Current hour = last timestamp that is not after "now". The API returns Dhaka local
    # times as "YYYY-MM-DDTHH:MM", so string comparison follows time order.
    now = now.astimezone(DHAKA) if now else datetime.now(DHAKA)
    stamp = now.strftime("%Y-%m-%dT%H:00")
    past_count = sum(t <= stamp for t in times)
    if past_count == 0 or len(times) - past_count < 48:
        raise ValueError("Weather data does not cover the current time and the next 48 hours")
    return summarize_hourly(precip, past_count - 1)
