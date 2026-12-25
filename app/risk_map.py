"""Color-coded pilot district map helper for Streamlit (uses PyDeck)."""

from __future__ import annotations

import pandas as pd

from floodsense.config import DISTRICTS

LEVEL_COLORS = {
    "Low": [46, 204, 113, 200],
    "Medium": [241, 196, 15, 220],
    "High": [231, 76, 60, 235],
}


def build_risk_dataframe(predictions: list[dict]) -> pd.DataFrame:
    """Build a DataFrame with coordinates, risk level, and RGB color for PyDeck."""
    rows = []
    for p in predictions:
        d = DISTRICTS[p["district"]]
        level = p["level"]
        rows.append(
            {
                "district": d.name_en,
                "district_bn": d.name_bn,
                "lat": d.lat,
                "lon": d.lon,
                "probability_pct": round(p["probability"] * 100, 1),
                "level": level,
                "color": LEVEL_COLORS.get(level, [149, 165, 166, 200]),
            }
        )
    return pd.DataFrame(rows)


def render_risk_map(st, predictions: list[dict]) -> None:
    """Render an interactive color-coded ScatterplotLayer map in Streamlit."""
    import pydeck as pdk

    df = build_risk_dataframe(predictions)
    layer = pdk.Layer(
        "ScatterplotLayer",
        data=df,
        get_position="[lon, lat]",
        get_fill_color="color",
        get_radius=18000,
        pickable=True,
    )
    view = pdk.ViewState(latitude=25.1, longitude=90.5, zoom=6.5)
    tooltip = {
        "text": "{district} ({district_bn})\nRisk: {level}\nProbability: {probability_pct}%"
    }
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip))
