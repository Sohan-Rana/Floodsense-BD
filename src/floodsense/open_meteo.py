"""Live rainfall inputs from the free Open-Meteo forecast API (no API key required)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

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


def fetch_weather(
    district_key: str,
    timeout: float = 10.0,
    now: datetime | None = None,
    retries: int = 2,
) -> WeatherInputs:
    """Fetch 7 past days + 3 forecast days of hourly rain for a pilot district with retry."""
    import time

    d = DISTRICTS[district_key]
    params = {
        "latitude": d.lat,
        "longitude": d.lon,
        "hourly": "precipitation",
        "past_days": 7,
        "forecast_days": 3,
        "timezone": "Asia/Dhaka",
    }
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(API_URL, params=params, timeout=timeout)
            resp.raise_for_status()
            break
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_exc = exc
            if attempt == retries:
                raise
            time.sleep(0.5 * (2**attempt))
    else:
        raise last_exc  # pragma: no cover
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
