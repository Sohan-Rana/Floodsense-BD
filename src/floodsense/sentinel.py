"""Sentinel-1 surface-water observations for Sunamganj (2015-2018).

The file holds one row per satellite scene: ``date, orbit, pass,
coverage_percent, land_km2, water_km2``. ``water_km2`` includes permanent
water (rivers, haors, ponds), so it is *not* a flood label. Scenes from
different orbits cover different parts of the area, so only scenes with
(near) full coverage are comparable over time.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_FILE = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "sunamganj"
    / "sunamganj_s1_water_2015-2018.csv"
)

FULL_COVERAGE_PERCENT = 99.5
OUTLIER_RATIO = 0.4  # scene below 40 % of its orbit's rolling median
OUTLIER_MIN_MEDIAN_KM2 = 300.0
ROLLING_SCENES = 7


def load_scenes(path: Path | str = DATA_FILE) -> pd.DataFrame:
    """Load scenes sorted by date with derived columns."""
    df = pd.read_csv(path, parse_dates=["date"])
    df = df.sort_values(["date", "orbit"]).reset_index(drop=True)
    df["orbit"] = df["orbit"].astype(int)
    df["full_coverage"] = df["coverage_percent"] >= FULL_COVERAGE_PERCENT
    df["water_share_percent"] = 100 * df["water_km2"] / df["land_km2"]
    df["possible_outlier"] = _flag_outliers(df)
    return df


def _flag_outliers(df: pd.DataFrame) -> pd.Series:
    """Flag scenes whose water area is far below the orbit's local median.

    A sudden collapse of the measured water area in a single scene is more
    likely a radar/processing artefact (wind, wet snow, speckle) than a real
    change, so these scenes are marked but never deleted.
    """
    flags = pd.Series(False, index=df.index)
    for _, group in df.groupby("orbit"):
        median = (
            group["water_km2"]
            .rolling(ROLLING_SCENES, center=True, min_periods=3)
            .median()
        )
        low = (group["water_km2"] < OUTLIER_RATIO * median) & (
            median > OUTLIER_MIN_MEDIAN_KM2
        )
        flags.loc[group.index] = low
    return flags


def full_coverage_series(df: pd.DataFrame) -> pd.Series:
    """Comparable time series: full-coverage, non-outlier scenes by date."""
    ok = df[df["full_coverage"] & ~df["possible_outlier"]]
    return ok.groupby("date")["water_km2"].mean().sort_index()


def correlate_with_discharge(
    water: pd.Series, discharge: pd.Series, max_gap_days: int = 1
) -> dict[str, float | int]:
    """Spearman correlation between water area and river discharge.

    Each scene is paired with the discharge on the closest day within
    ``max_gap_days``. Returns ``{"n": ..., "spearman": ...}``.
    """
    d = discharge.copy()
    d.index = pd.to_datetime(d.index)
    d = d.sort_index()
    left = water.rename("water").reset_index().rename(columns={"index": "date"})
    left.columns = ["date", "water"]
    right = d.rename("discharge").reset_index()
    right.columns = ["date", "discharge"]
    merged = pd.merge_asof(
        left.sort_values("date"),
        right.sort_values("date"),
        on="date",
        direction="nearest",
        tolerance=pd.Timedelta(days=max_gap_days),
    ).dropna()
    if len(merged) < 5:
        return {"n": int(len(merged)), "spearman": float("nan")}
    rho = merged["water"].corr(merged["discharge"], method="spearman")
    return {"n": int(len(merged)), "spearman": float(rho)}
