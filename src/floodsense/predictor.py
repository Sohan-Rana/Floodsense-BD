"""High-level inference API combining model, risk level, impact and alert text."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from .alerts import build_alert_bn, build_alert_en, build_reasons
from .config import DISTRICTS, HORIZON_HOURS
from .features import FEATURES, estimate_river_ratio
from .model import TrainedModel
from .risk import Impact, impact_assessment, risk_level


def validate_inputs(
    rain_24h: float,
    rain_72h: float,
    rain_7d: float,
    forecast_rain_48h: float,
    river_level_ratio: float | None = None,
    river_trend_24h: float = 0.0,
    soil_moisture: float = 0.5,
) -> None:
    """Raise ValueError for impossible inputs."""
    values = [rain_24h, rain_72h, rain_7d, forecast_rain_48h, river_trend_24h, soil_moisture]
    if river_level_ratio is not None:
        values.append(river_level_ratio)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("All inputs must be finite numbers")
    if min(rain_24h, rain_72h, rain_7d, forecast_rain_48h) < 0:
        raise ValueError("Rainfall cannot be negative")
    tol = 1e-6  # allow for floating point rounding in summed rainfall
    if rain_24h > rain_72h + tol or rain_72h > rain_7d + tol:
        raise ValueError("Rainfall totals must satisfy: 24 h <= 72 h <= 7 days")
    if not 0.0 <= soil_moisture <= 1.0:
        raise ValueError("soil_moisture must be between 0 and 1")
    if river_level_ratio is not None and river_level_ratio < 0:
        raise ValueError("river_level_ratio cannot be negative")


@dataclass(frozen=True)
class Prediction:
    district: str
    probability: float
    level: str
    exposed_population: int
    exposed_cropland_ha: int
    alert_bn: str
    alert_en: str
    reasons_bn: tuple[str, ...] = ()
    reasons_en: tuple[str, ...] = ()


def predict(
    model: TrainedModel,
    district_key: str,
    rain_24h: float,
    rain_72h: float,
    rain_7d: float,
    forecast_rain_48h: float,
    river_level_ratio: float | None = None,
    river_trend_24h: float = 0.0,
    soil_moisture: float = 0.5,
) -> Prediction:
    if district_key not in DISTRICTS:
        raise KeyError(f"Unknown district '{district_key}'. Choose from: {', '.join(DISTRICTS)}")
    validate_inputs(
        rain_24h, rain_72h, rain_7d, forecast_rain_48h, river_level_ratio, river_trend_24h, soil_moisture
    )
    d = DISTRICTS[district_key]
    # Only a supplied reading can force High; the rainfall-based estimate is too crude for that.
    supplied_river_ratio = river_level_ratio
    at_danger_level = river_level_ratio is not None and river_level_ratio >= 1.0
    if river_level_ratio is None:
        river_level_ratio = estimate_river_ratio(rain_7d)

    row = pd.DataFrame(
        [
            {
                "rain_24h": rain_24h,
                "rain_72h": rain_72h,
                "rain_7d": rain_7d,
                "forecast_rain_48h": forecast_rain_48h,
                "river_level_ratio": river_level_ratio,
                "river_trend_24h": river_trend_24h,
                "soil_moisture": soil_moisture,
                "elevation_m": d.elevation_m,
                "river_dist_km": d.river_dist_km,
            }
        ]
    )[FEATURES]
    prob = float(model.estimator.predict_proba(row)[0, 1])
    level = "High" if at_danger_level else risk_level(prob)
    impact = Impact(0, 0) if level == "Low" else impact_assessment(district_key, prob)
    reasons_bn, reasons_en = build_reasons(
        rain_24h=rain_24h,
        rain_72h=rain_72h,
        forecast_rain_48h=forecast_rain_48h,
        river_level_ratio=supplied_river_ratio,
        river_trend_24h=river_trend_24h,
        soil_moisture=soil_moisture,
    )
    return Prediction(
        district=district_key,
        probability=prob,
        level=level,
        exposed_population=impact.exposed_population,
        exposed_cropland_ha=impact.exposed_cropland_ha,
        alert_bn=build_alert_bn(district_key, level, HORIZON_HOURS),
        alert_en=build_alert_en(district_key, level, HORIZON_HOURS),
        reasons_bn=reasons_bn,
        reasons_en=reasons_en,
    )
