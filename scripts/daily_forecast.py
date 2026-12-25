"""Fetch live weather for all pilot districts, save latest JSON, and alert on High risk."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from floodsense.config import DISTRICTS
from floodsense.model import ensure_model
from floodsense.notifier import send_telegram_alert
from floodsense.open_meteo import fetch_weather
from floodsense.predictor import predict

OUT_PATH = Path("data/latest_forecast.json")
# The bundled model is trained on synthetic data, so every message must say so.
PROTOTYPE_NOTE = "পরীক্ষামূলক বার্তা (কৃত্রিম ডেটায় প্রশিক্ষিত মডেল)। এটি সরকারি সতর্কতা নয়।"


def run() -> dict:
    model = ensure_model()
    results = []

    for key in DISTRICTS:
        w = fetch_weather(key)
        pred = predict(
            model,
            district_key=key,
            rain_24h=w.rain_24h,
            rain_72h=w.rain_72h,
            rain_7d=w.rain_7d,
            forecast_rain_48h=w.forecast_rain_48h,
            soil_moisture=w.soil_moisture,
        )
        results.append(
            {
                "district": key,
                "probability": round(pred.probability, 4),
                "level": pred.level,
                "exposed_population": pred.exposed_population,
                "exposed_cropland_ha": pred.exposed_cropland_ha,
                "reasons_bn": list(pred.reasons_bn),
                "reasons_en": list(pred.reasons_en),
                "alert_bn": pred.alert_bn,
                "alert_en": pred.alert_en,
            }
        )
        if pred.level == "High":
            send_telegram_alert(f"{PROTOTYPE_NOTE}\n{pred.alert_bn}")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "districts": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


if __name__ == "__main__":
    out = run()
    print(f"Saved forecast for {len(out['districts'])} districts to {OUT_PATH}")
