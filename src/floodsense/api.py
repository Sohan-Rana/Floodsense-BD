"""Lightweight FastAPI endpoint for Floodsense-BD predictions."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import DISTRICTS
from .model import ensure_model
from .predictor import predict

app = FastAPI(title="Floodsense-BD API", version="0.1.0")
_MODEL = None


def _get_model():
    global _MODEL
    if _MODEL is None:
        _MODEL = ensure_model()
    return _MODEL


class PredictRequest(BaseModel):
    district: str = Field(..., examples=["sunamganj"])
    rain_24h: float = Field(..., ge=0)
    rain_72h: float = Field(..., ge=0)
    rain_7d: float = Field(..., ge=0)
    forecast_rain_48h: float = Field(..., ge=0)
    river_level_ratio: float | None = Field(default=None, ge=0)
    river_trend_24h: float = 0.0
    soil_moisture: float = Field(default=0.5, ge=0, le=1)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/districts")
def list_districts() -> list[dict]:
    return [
        {
            "key": d.key,
            "name_en": d.name_en,
            "name_bn": d.name_bn,
            "lat": d.lat,
            "lon": d.lon,
        }
        for d in DISTRICTS.values()
    ]


@app.post("/predict")
def predict_endpoint(req: PredictRequest) -> dict:
    if req.district not in DISTRICTS:
        raise HTTPException(status_code=404, detail=f"Unknown district: {req.district}")
    try:
        res = predict(
            _get_model(),
            district_key=req.district,
            rain_24h=req.rain_24h,
            rain_72h=req.rain_72h,
            rain_7d=req.rain_7d,
            forecast_rain_48h=req.forecast_rain_48h,
            river_level_ratio=req.river_level_ratio,
            river_trend_24h=req.river_trend_24h,
            soil_moisture=req.soil_moisture,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "district": res.district,
        "probability": round(res.probability, 4),
        "level": res.level,
        "exposed_population": res.exposed_population,
        "exposed_cropland_ha": res.exposed_cropland_ha,
        "alert_bn": res.alert_bn,
        "alert_en": res.alert_en,
        "reasons_bn": list(res.reasons_bn),
        "reasons_en": list(res.reasons_en),
    }
