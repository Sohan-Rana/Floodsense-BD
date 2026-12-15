"""FloodSense BD dashboard. Run with: streamlit run app/streamlit_app.py"""

from __future__ import annotations

import html
import sys
from collections import Counter
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

# Make the `src/` package importable on hosts (e.g. Streamlit Cloud) that do not install it.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import altair as alt
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from floodsense.config import DISTRICTS, HORIZON_HOURS, LOW_MAX, MEDIUM_MAX, SCENARIOS
from floodsense import highflow, sentinel
from floodsense.flood_api import fetch_discharge, fetch_discharge_at, summarize
from floodsense.model import ensure_model
from floodsense.open_meteo import DHAKA, fetch_daily_rain_at, fetch_weather
from floodsense.predictor import predict, validate_inputs

# Risk palette: mid shades that stay readable in both light and dark mode. Switching the theme does not
# rerun the script, so custom HTML below must not depend on which theme is active.
RISK = {
    # "map" is a deeper shade for the light, full-colour map tiles.
    "High": {"color": "#DC2626", "tint": "rgba(220, 38, 38, 0.10)", "name": "red", "map": "#DC2626"},
    "Medium": {"color": "#D97706", "tint": "rgba(217, 119, 6, 0.09)", "name": "orange", "map": "#D97706"},
    "Low": {"color": "#16A34A", "tint": "rgba(22, 163, 74, 0.08)", "name": "green", "map": "#16A34A"},
}
FEATURE_LABELS = {
    "rain_24h": "Rain, 24 h",
    "rain_72h": "Rain, 72 h",
    "rain_7d": "Rain, 7 days",
    "forecast_rain_48h": "Forecast, 48 h",
    "river_level_ratio": "River level",
    "river_trend_24h": "River trend",
    "soil_moisture": "Soil moisture",
    "elevation_m": "Elevation",
    "river_dist_km": "River distance",
}
MANUAL, LIVE = "Manual", "Live weather"
BANGLA, ENGLISH = "বাংলা", "English"

CSS = """
<style>
@import url("https://fonts.googleapis.com/css2?family=Hind+Siliguri:wght@400;500;600&family=Inter:wght@400;500;600;700&display=swap");
.block-container { padding-top: 4.5rem; padding-bottom: 3rem; max-width: 1200px; }
.fs-label {
  font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
  color: inherit; opacity: 0.72; margin: 0.75rem 0 0.15rem;
}
/* Sidebar scenario buttons: compact, and the active one tinted like the segmented control. */
[data-testid="stSidebar"] [data-testid^="stBaseButton"] {
  padding: 0.25rem 0.4rem; min-height: 2.25rem; font-size: 0.875rem; white-space: nowrap;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
  background: rgba(59, 130, 246, 0.14); color: inherit; border-color: rgba(59, 130, 246, 0.55);
}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]:hover {
  background: rgba(59, 130, 246, 0.22); color: inherit; border-color: #3B82F6;
}
.fs-alert {
  border-left: 4px solid var(--c); background: var(--t); border-radius: 10px;
  padding: 1rem 1.25rem;
}
.fs-alert-meta {
  font-size: 0.78rem; font-weight: 600; letter-spacing: 0.04em; color: var(--c);
  text-transform: uppercase;
}
.fs-alert-msg { font-size: 1.05rem; line-height: 1.65; color: inherit; margin: 0.5rem 0 0.4rem; }
.fs-alert-note { font-size: 0.82rem; line-height: 1.5; color: inherit; opacity: 0.72; margin: 0; }
.fs-alert-msg:first-child { margin-top: 0; }
/* Big risk + probability cards above the alert. */
.fs-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.75rem; }
.fs-stat { border: 1px solid rgba(128, 128, 128, 0.28); background: rgba(128, 128, 128, 0.08); border-radius: 10px; padding: 1rem 1.25rem; }
.fs-stat-risk { border-color: var(--c); background: var(--t); }
.fs-stat-label {
  font-size: 0.75rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: inherit; opacity: 0.72;
}
.fs-stat-value { font-size: 2.6rem; font-weight: 650; line-height: 1.15; margin: 0.3rem 0 0.35rem; color: inherit; }
.fs-stat-risk .fs-stat-value { color: var(--c); }
.fs-stat-sub { font-size: 0.85rem; color: inherit; opacity: 0.72; }
/* No fullscreen button on the table or the "How the model works" chart. */
[data-testid="stElementToolbar"] button[aria-label="Fullscreen"] { display: none; }
</style>
"""

st.set_page_config(page_title="FloodSense BD", page_icon=":material/flood:", layout="wide", initial_sidebar_state=320)
st.html(CSS)


@st.cache_resource(show_spinner="Preparing model...")
def get_model():
    return ensure_model()


@st.cache_data(ttl=1800, show_spinner=False)
def get_weather(district_key: str):
    return fetch_weather(district_key), datetime.now(DHAKA)


@st.cache_data(ttl=1800, show_spinner=False)
def get_discharge(district_key: str):
    """Live GloFAS river discharge for a district (cached like the weather)."""
    return fetch_discharge(district_key), datetime.now(DHAKA)


@st.cache_resource(show_spinner="Training the Sunamganj high-flow model on real data...")
def get_highflow_model():
    return highflow.train()


@st.cache_data(ttl=1800, show_spinner=False)
def get_highflow_live():
    """Score today's Sunamganj high-flow risk from live discharge and rain at the experiment's grid points."""
    q = fetch_discharge_at(25.08, 91.38, past_days=10, forecast_days=1)
    rain = fetch_daily_rain_at(25.06, 91.36, past_days=10, forecast_days=1)
    today = datetime.now(DHAKA).date()
    discharge = dict(zip(q.dates, q.values))
    # Use only days where both series are known (the forecast day has no observed rain yet).
    return highflow.predict_latest(get_highflow_model(), discharge, rain, today)


@st.cache_data(show_spinner=False)
def get_sentinel():
    return sentinel.load_scenes()


def compact(n: float) -> str:
    """1875000 -> '1.9M', 150000 -> '150k'."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}k"
    return f"{n:,.0f}"


def label(text: str) -> None:
    st.html(f'<p class="fs-label">{html.escape(text)}</p>')


model = get_model()

# ---- Sidebar inputs -------------------------------------------------------------------
# Sliders start in the dry scenario; the buttons below load the other examples.
for name, value in SCENARIOS["dry spell"].items():
    st.session_state.setdefault(name, value)

manual, gauges = {}, {}  # gauges (live mode): district key -> (river level ratio, 24 h trend)
with st.sidebar:
    label("Data source")
    mode = st.segmented_control(
        "Data source", [MANUAL, LIVE], default=MANUAL, required=True, key="mode",
        label_visibility="collapsed", width="stretch",
    )

    if mode == MANUAL:
        label("Scenario")
        scenarios = [("Dry", "dry spell"), ("Monsoon", "normal monsoon"), ("Heavy rain", "heavy rain")]
        for column, (text, scenario) in zip(st.columns(3, gap="xsmall"), scenarios):
            active = all(st.session_state.get(k) == v for k, v in SCENARIOS[scenario].items())
            with column:
                st.button(
                    text, on_click=st.session_state.update, args=(SCENARIOS[scenario],),
                    type="primary" if active else "secondary", width="stretch",
                )

        label("Rainfall")
        manual = dict(
            rain_24h=st.slider("Last 24 hours", 0, 250, key="rain_24h", format="%d mm"),
            rain_72h=st.slider("Last 72 hours", 0, 500, key="rain_72h", format="%d mm"),
            rain_7d=st.slider("Last 7 days", 0, 900, key="rain_7d", format="%d mm"),
            forecast_rain_48h=st.slider("Forecast, next 48 hours", 0, 400, key="forecast_rain_48h", format="%d mm"),
        )
        label("Ground and river")
        manual["soil_moisture"] = st.slider(
            "Soil moisture", 0.1, 1.0, key="soil_moisture", format="%.2f", help="0 = dry, 1 = saturated.",
        )
        river_ratio = st.slider(
            "River level ÷ danger level", 0.2, 1.6, step=0.01, key="river_level_ratio", format="%.2f",
            help="1.0 = danger level. This scenario value is applied to every district.",
        )
        river_trend = st.slider(
            "River trend over 24 h", -0.2, 0.3, step=0.01, key="river_trend_24h", format="%+.2f",
        )
    else:
        label("River gauges (optional)")
        st.caption(
            "Rainfall and soil moisture come from Open-Meteo. Switch on a district to enter its river gauge "
            "reading (for example from FFWC/BWDB); the others use a rough estimate from rainfall."
        )
        for key, d in DISTRICTS.items():
            if st.toggle(d.name_en, key=f"has_{key}"):
                level_col, trend_col = st.columns(2, gap="xsmall")
                gauges[key] = (
                    level_col.number_input(
                        "Level ÷ danger", 0.0, 2.0, 0.85, 0.01, key=f"ratio_{key}", format="%.2f",
                        help="River level divided by the local danger level (1.0 = danger level).",
                    ),
                    trend_col.number_input(
                        "24 h change", -0.5, 0.5, 0.0, 0.01, key=f"trend_{key}", format="%.2f",
                        help="Change in the level ratio over the last 24 hours.",
                    ),
                )

# ---- Header ---------------------------------------------------------------------------
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.title("FloodSense BD", anchor=False, width="content")
    st.badge("Prototype · district model uses synthetic data", color="gray")

if mode == MANUAL:
    try:
        validate_inputs(river_level_ratio=river_ratio, river_trend_24h=river_trend, **manual)
    except ValueError as exc:
        st.error(str(exc), icon=":material/error:")
        st.stop()

# ---- Predictions ----------------------------------------------------------------------
rows, predictions, errors, fetched = [], {}, [], []
with st.spinner("Fetching live rainfall...") if mode == LIVE else nullcontext():
    for key, d in DISTRICTS.items():
        try:
            if mode == MANUAL:
                inputs = dict(manual, river_level_ratio=river_ratio, river_trend_24h=river_trend)
            else:
                w, fetched_at = get_weather(key)
                fetched.append(fetched_at)
                inputs = dict(
                    rain_24h=w.rain_24h, rain_72h=w.rain_72h, rain_7d=w.rain_7d,
                    forecast_rain_48h=w.forecast_rain_48h, soil_moisture=w.soil_moisture,
                )
                # Without a gauge reading, None makes predict() use the rainfall-based estimate.
                ratio, trend = gauges.get(key, (None, 0.0))
                inputs.update(river_level_ratio=ratio, river_trend_24h=trend)
            p = predict(model, key, **inputs)
        except Exception as exc:  # network or API problems should not crash the dashboard
            errors.append(f"{d.name_en}: {exc}")
            continue
        predictions[key] = p
        rows.append(
            {
                "District": d.name_en,
                "Risk": p.level,
                "Flood probability": round(p.probability * 100),
                "Exposed people (est.)": p.exposed_population or None,  # blank (—) when Low
                **({} if mode == MANUAL else {"River": "Gauge" if key in gauges else "Est."}),
            }
        )

source = "Manual scenario" if mode == MANUAL else "Live rainfall from Open-Meteo"
if fetched:
    source += f" · fetched {min(fetched):%H:%M} Dhaka time"
st.caption(f"{HORIZON_HOURS}-hour flood risk for {len(DISTRICTS)} pilot districts in Bangladesh · {source}")

if errors:
    st.warning(
        "Live weather is unavailable for some districts:\n\n" + "\n".join(f"- {e}" for e in errors),
        icon=":material/cloud_off:",
    )
if not predictions:
    st.stop()

# ---- Early warning --------------------------------------------------------------------
st.subheader("Early warning", anchor=False)
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    choice = st.pills(
        "District", list(predictions), default=next(iter(predictions)), required=True, key="district",
        format_func=lambda k: DISTRICTS[k].name_en, label_visibility="collapsed", width="stretch", wrap=True,
    )
    lang = st.segmented_control(
        "Language", [BANGLA, ENGLISH], default=BANGLA, required=True, key="lang", label_visibility="collapsed",
    )

p, d = predictions[choice], DISTRICTS[choice]
style = RISK[p.level]
message, _, note = (p.alert_bn if lang == BANGLA else p.alert_en).partition("\n")
colours = f'--c:{style["color"]};--t:{style["tint"]}'
st.html(
    f'<div class="fs-stats" style="{colours}">'
    '<div class="fs-stat fs-stat-risk">'
    '<div class="fs-stat-label">Risk level</div>'
    f'<div class="fs-stat-value">{p.level} risk</div>'
    f'<div class="fs-stat-sub">Low &lt; {LOW_MAX:.0%} · Medium {LOW_MAX:.0%}–{MEDIUM_MAX:.0%} · High &gt; {MEDIUM_MAX:.0%} or river at danger</div>'
    "</div>"
    '<div class="fs-stat">'
    '<div class="fs-stat-label">Flood probability</div>'
    f'<div class="fs-stat-value">{p.probability:.0%}</div>'
    f'<div class="fs-stat-sub">Within the next {HORIZON_HOURS} hours</div>'
    "</div>"
    "</div>"
)
meta = []  # risk and probability are in the cards above; exposure only matters above Low
if p.level != "Low":
    meta = [f"~{compact(p.exposed_population)} people exposed", f"~{compact(p.exposed_cropland_ha)} ha cropland"]
st.html(
    f'<div class="fs-alert" style="{colours}">'
    + (f'<div class="fs-alert-meta">{html.escape(" · ".join(meta))}</div>' if meta else "")
    + f'<p class="fs-alert-msg" lang="{"bn" if lang == BANGLA else "en"}">{html.escape(message)}</p>'
    f'<p class="fs-alert-note">{html.escape(note)}</p>'
    "</div>"
)

# ---- District overview ----------------------------------------------------------------
st.space("small")
st.subheader("District overview", anchor=False)
counts = Counter(p.level for p in predictions.values())
# Only levels with at least one district get a card; cards keep a fixed width (quarter row).
levels = [level for level in ("High", "Medium", "Low") if counts[level]]
cards = st.columns(4, gap="small")
for column, level in zip(cards, levels):
    column.metric(f":{RISK[level]['name']}[●] {level} risk", f"{counts[level]} of {len(predictions)}", border=True)
cards[len(levels)].metric(
    "Exposed people (est.)", compact(sum(p.exposed_population for p in predictions.values())), border=True,
    help="Indicative screening estimate: district population × low-lying share × flood probability.",
)

st.space("small")

# ---- Map + table ----------------------------------------------------------------------
left, right = st.columns([1, 1], gap="medium")
with left:
    fmap = folium.Map(
        location=[25.0, 90.6], zoom_start=7, tiles="OpenStreetMap",
        scrollWheelZoom=False, zoom_control=True,
    )
    for key, p in predictions.items():
        d, color = DISTRICTS[key], RISK[p.level]["map"]
        radius = 9 + 13 * p.probability
        # White halo underneath keeps circles readable over the busy, full-colour tiles.
        folium.CircleMarker(
            location=[d.lat, d.lon], radius=radius, color="#FFFFFF", weight=5, opacity=0.9, fill=False,
            interactive=False,
        ).add_to(fmap)
        folium.CircleMarker(
            location=[d.lat, d.lon],
            radius=radius,
            color=color,
            weight=2,
            fill=True,
            fill_color=color,
            fill_opacity=0.35,
            tooltip=f"<b>{d.name_en}</b> · {d.name_bn}<br>{p.level} risk · {p.probability:.0%}",
        ).add_to(fmap)
        # Name label: an invisible marker with a permanent tooltip, so no marker images are loaded.
        folium.CircleMarker(
            location=[d.lat, d.lon], radius=0, weight=0, interactive=False,
            tooltip=folium.Tooltip(
                d.name_en, sticky=False, permanent=True, direction="right",
                offset=(int(radius + 3), 0), class_name="fs-map-label",
            ),
        ).add_to(fmap)
    fmap.get_root().header.add_child(folium.Element(
        "<style>.leaflet-container{font-family:Inter,system-ui,sans-serif}"
        ".fs-map-label{background:none;border:0;box-shadow:none;padding:0;color:#111111;"
        "font:700 11px Inter,system-ui,sans-serif;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff}"
        ".fs-map-label:before{display:none}"
        ".leaflet-control-attribution{font-size:10px!important}</style>"
    ))
    lats = [DISTRICTS[k].lat for k in predictions]
    lons = [DISTRICTS[k].lon for k in predictions]
    fmap.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(70, 70))
    st_folium(fmap, height=380, use_container_width=True, returned_objects=[], key="map")

with right:
    # Sort on the exact probability (rows and predictions share an order), not the rounded %.
    probabilities = [p.probability for p in predictions.values()]
    table = pd.DataFrame(rows).iloc[sorted(range(len(rows)), key=lambda i: -probabilities[i])]
    st.dataframe(
        table.style.map(lambda v: f"color: {RISK[v]['color']}; font-weight: 600", subset=["Risk"]),
        hide_index=True,
        width="stretch",
        placeholder="—",
        column_config={
            "District": st.column_config.TextColumn("District"),
            "Risk": st.column_config.TextColumn("Risk", width="small"),
            "Flood probability": st.column_config.ProgressColumn(
                "Probability", min_value=0, max_value=100, format="%d%%", color="#8A8A8A",
                width="medium" if mode == MANUAL else 130,
            ),
            "Exposed people (est.)": st.column_config.NumberColumn(
                "Exposed", format="compact", width="small", help="Estimated people exposed. Blank when risk is Low.",
            ),
            "River": st.column_config.TextColumn("River", width=64, help="Gauge = entered reading. Est. = estimated from rainfall."),
        },
    )
    st.caption("Circle size and colour on the map show each district's flood probability and risk level.")
    if mode == LIVE and any(k not in gauges for k in predictions):
        st.caption(
            ":material/info: Districts marked *Est.* have no gauge reading. Their river level is a "
            "rough estimate from rainfall, so treat those results with extra caution."
        )

# ---- Table download -------------------------------------------------------------------
st.download_button(
    "Download table (CSV)", table.to_csv(index=False).encode("utf-8"),
    file_name="floodsense_districts.csv", mime="text/csv", icon=":material/download:", key="download_table",
)

# ---- Real-data views ------------------------------------------------------------------
st.space("small")
st.subheader("Real-data views", anchor=False)
st.caption(
    "These tabs use real, non-synthetic data (Open-Meteo / GloFAS modelled discharge and Sentinel-1 scenes). "
    "They are separate from the district risk model above, which is trained on synthetic data."
)
tab_river, tab_high, tab_s1 = st.tabs(["River discharge", "Sunamganj high-flow model", "Sentinel-1 water"])

with tab_river:
    if mode != LIVE:
        st.info("Switch the data source to **Live weather** to see current river discharge.", icon=":material/info:")
    else:
        discharge_rows, discharge_errors = [], []
        for key, dist in DISTRICTS.items():
            try:
                series, _ = get_discharge(key)
                sm = summarize(series)
            except Exception as exc:
                discharge_errors.append(f"{dist.name_en}: {exc}")
                continue
            discharge_rows.append({
                "District": dist.name_en,
                "Discharge today (m³/s)": round(sm.discharge),
                "3-day change (m³/s)": None if sm.change_3d is None else round(sm.change_3d),
                "Peak, next 3 days (m³/s)": None if sm.peak_next_3d is None else round(sm.peak_next_3d),
            })
        if discharge_errors:
            st.warning(
                "River discharge is unavailable for some districts:\n\n" + "\n".join(f"- {e}" for e in discharge_errors),
                icon=":material/cloud_off:",
            )
        if discharge_rows:
            st.dataframe(pd.DataFrame(discharge_rows), hide_index=True, width="stretch", placeholder="—")
        st.caption(
            "Source: Open-Meteo Flood API (GloFAS, ~5 km grid). These are modelled discharges, not gauge readings, "
            "and no official discharge danger level exists, so they are not converted into the river level used "
            "by the district model above."
        )

with tab_high:
    hf = get_highflow_model()
    m = hf.metrics
    st.markdown(
        f"A logistic regression trained on **real data for Sunamganj (2000-2017)** estimates whether discharge "
        f"will exceed **{hf.threshold:,.0f} m³/s** (the 90th percentile of 2000-2017) within the next 2 days. "
        f"This level is a statistical high-flow threshold, **not an official danger level**."
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("High-flow days caught (2018-2025)", f"{m['model'].tp} of {m['positive_days']}", border=True)
    c2.metric("False alarms", m["model"].fp, border=True)
    c3.metric("Rises warned before crossing", f"{m['model_crossings_warned']} of {m['crossings']}", border=True,
              help="Days when discharge was not yet high and then crossed the threshold.")
    st.caption(
        f"Persistence baseline (tomorrow = today): {m['persistence'].tp} caught, {m['persistence'].fp} false alarms, "
        f"{m['persistence_crossings_warned']} of {m['crossings']} rises warned. Only {m['crossings']} crossings were "
        "in the test period, so these numbers are indicative, not a precise accuracy."
    )
    if mode != LIVE:
        st.info("Switch to **Live weather** to score today's Sunamganj conditions.", icon=":material/info:")
    else:
        try:
            pred = get_highflow_live()
        except Exception as exc:
            st.warning(f"Could not score live conditions: {exc}", icon=":material/cloud_off:")
        else:
            a, b = st.columns(2)
            a.metric(f"High-flow probability ({pred.day:%d %b})", f"{pred.probability:.0%}", border=True)
            b.metric("Discharge now", f"{pred.discharge:,.0f} m³/s", border=True,
                     delta="above threshold" if pred.above_now else "below threshold", delta_color="off")
            if pred.warn:
                st.warning("The model signals a likely high-flow event in the next 2 days.", icon=":material/warning:")
            else:
                st.success("No high-flow signal for the next 2 days.", icon=":material/check_circle:")
    st.caption(
        "Sunamganj only (the one district with local history here). Modelled inputs, not gauge data. "
        "Not an official warning and not a verified flood."
    )

with tab_s1:
    scenes = get_sentinel()
    full = scenes[scenes["full_coverage"]]
    shown = st.toggle("Hide possible outliers", value=True, key="s1_hide_outliers")
    data = scenes[scenes["full_coverage"] & ~scenes["possible_outlier"]] if shown else full
    st.markdown(
        f"**{len(scenes)} Sentinel-1 scenes (2015-2018)** over Sunamganj; {len(full)} have full coverage and are "
        "comparable over time. The water area includes permanent water, so it is **not a flood map**."
    )
    chart = (
        alt.Chart(data[["date", "water_km2", "orbit"]])
        .mark_line(point=True, color="#2563EB")
        .encode(
            x=alt.X("date:T", title=None),
            y=alt.Y("water_km2:Q", title="Water area (km²)"),
            tooltip=[alt.Tooltip("date:T"), alt.Tooltip("water_km2:Q", format=".0f"), alt.Tooltip("orbit:N")],
        )
    )
    st.altair_chart(chart, width="stretch")
    flagged = int((scenes["full_coverage"] & scenes["possible_outlier"]).sum())
    st.caption(
        f"Full-coverage scenes only (orbit 41). {flagged} full-coverage scene(s) are flagged as possible outliers "
        "(sudden drops to under 40% of the local median, likely radar artefacts). They are hidden by default, "
        "never deleted."
    )
    try:
        history = highflow.load_history()
        q = history["river_discharge_m3s"]
        series = sentinel.full_coverage_series(scenes)
        corr = sentinel.correlate_with_discharge(series, q)
        if corr["n"] >= 5:
            st.metric("Rank correlation with river discharge", f"{corr['spearman']:+.2f}",
                      help=f"Spearman, {corr['n']} scenes paired with same-day discharge.", border=True)
    except Exception:  # the correlation is a nice-to-have; never break the tab
        pass

# ---- About the model ------------------------------------------------------------------
st.space("small")
with st.expander("How the model works", icon=":material/insights:"):
    st.markdown(
        f"A random forest estimates the chance of a flood in the next {HORIZON_HOURS} hours. "
        f"Below {LOW_MAX:.0%} is **Low**, {LOW_MAX:.0%} to {MEDIUM_MAX:.0%} is **Medium**, and "
        f"{MEDIUM_MAX:.0%} or more is **High**. A river gauge reading at or above the danger level is "
        "always High. The model is trained on **synthetic data**, so its scores do not describe "
        "real-world accuracy."
    )
    importances = pd.DataFrame(
        {"Input": [FEATURE_LABELS.get(k, k) for k in model.importances], "Influence": list(model.importances.values())}
    )
    chart = (
        alt.Chart(importances, padding={"left": 24, "right": 8, "top": 4, "bottom": 4})
        .mark_bar(color="#737373", cornerRadiusEnd=3, height=14)
        .encode(
            x=alt.X("Influence:Q", title=None, axis=alt.Axis(format="%", tickCount=4, grid=False, domain=False)),
            y=alt.Y("Input:N", sort="-x", title=None, axis=alt.Axis(ticks=False, domain=False, labelLimit=160)),
            tooltip=[alt.Tooltip("Input:N"), alt.Tooltip("Influence:Q", format=".0%")],
        )
        .properties(height=26 * len(importances))
        .configure_view(stroke=None)
    )
    st.altair_chart(chart, width="stretch")
    st.caption("How much each input influences the model's score (feature importance).")

st.space("small")
st.caption(
    "Prototype for decision support only. It is not an official flood warning and does not replace "
    "FFWC/BWDB forecasts. Always follow local authorities. Emergency: 999."
)

