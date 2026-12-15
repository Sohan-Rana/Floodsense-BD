"""Real-data high river-flow model for Sunamganj (the experiment in experiments/, packaged for the app).

Trained on real, non-synthetic data: Open-Meteo daily rain and modelled river discharge for 2000-2017 (files in
data/sunamganj), tested on 2018-2025. The target is "discharge above a high-flow threshold on either of the next
two days". The threshold is the 90th percentile of 2000-2017 discharge. It is not an official danger level, and
the target is not a verified flood.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "sunamganj"
RAIN_FILE = "open-meteo_rain_25.06N_91.36E_2000-2025.csv"
RIVER_FILE = "open-meteo_river_discharge_25.08N_91.38E_2000-2025.csv"

THRESHOLD_QUANTILE = 0.90
THRESHOLD_FIT_END = "2017-12-31"  # the threshold is computed from training years only
TRAIN_LAST_DAY = "2017-12-29"  # the target looks 2 days ahead, so the last training row is 2 days earlier
TEST_FIRST_DAY = "2018-01-01"
WARN_PROBABILITY = 0.5
FEATURES = ["q", "q_change1", "q_change3", "rain1", "rain3", "rain7"]
MIN_HISTORY_DAYS = 8  # rain7 and q_change3 need a week of daily values


def _read_open_meteo(path: Path) -> pd.Series:
    # Open-Meteo CSV: column names, one line of location values, a blank line, then the daily data.
    frame = pd.read_csv(path, skiprows=3, parse_dates=["time"]).set_index("time")
    return frame.iloc[:, 0].astype(float)


def load_history(data_dir: Path | None = None) -> pd.DataFrame:
    """Daily `rain_mm` and `river_discharge_m3s` for Sunamganj, 2000-2025, joined by date."""
    folder = Path(data_dir) if data_dir else DATA_DIR
    history = pd.concat(
        [
            _read_open_meteo(folder / RAIN_FILE).rename("rain_mm"),
            _read_open_meteo(folder / RIVER_FILE).rename("river_discharge_m3s"),
        ],
        axis=1,
    ).dropna()
    history.index.name = "date"
    return history


def make_features(q: pd.Series, rain: pd.Series) -> pd.DataFrame:
    """Model inputs for each day: discharge, its 1- and 3-day change, and 1/3/7-day rain."""
    return pd.DataFrame(
        {
            "q": q,
            "q_change1": q.diff(1),
            "q_change3": q.diff(3),
            "rain1": rain,
            "rain3": rain.rolling(3).sum(),
            "rain7": rain.rolling(7).sum(),
        }
    )


def make_target(q: pd.Series, threshold: float) -> pd.Series:
    """1 if discharge is above the threshold on either of the next two days; NaN if not known yet."""
    ahead = pd.concat([q.shift(-1), q.shift(-2)], axis=1)
    return (ahead.max(axis=1) > threshold).astype(float).where(ahead.notna().all(axis=1))


@dataclass(frozen=True)
class Counts:
    tp: int
    fp: int
    fn: int
    tn: int


@dataclass(frozen=True)
class HighFlowModel:
    estimator: object
    threshold: float  # m3/s, 90th percentile of 2000-2017 discharge
    metrics: dict  # test-period results (2018-2025), see `evaluate`


@dataclass(frozen=True)
class HighFlowPrediction:
    day: date
    discharge: float
    threshold: float
    probability: float  # chance that discharge is above the threshold on either of the next 2 days
    warn: bool  # probability >= WARN_PROBABILITY
    above_now: bool  # discharge is already above the threshold today


def _counts(truth: pd.Series, pred: pd.Series, mask=slice(None)) -> Counts:
    tn, fp, fn, tp = confusion_matrix(truth[mask], pred[mask], labels=[0, 1]).ravel()
    return Counts(int(tp), int(fp), int(fn), int(tn))


def evaluate(estimator, q: pd.Series, rain: pd.Series, threshold: float) -> dict:
    """Test-period (2018-2025) results of the model against the persistence rule (warn only if already high)."""
    X, y = make_features(q, rain), make_target(q, threshold)
    ok = X.notna().all(axis=1) & y.notna()
    test = ok & (X.index >= TEST_FIRST_DAY)
    prob = estimator.predict_proba(X[test])[:, 1]
    pred = pd.Series((prob >= WARN_PROBABILITY).astype(int), index=X[test].index)
    persistence = (X.q[test] > threshold).astype(int)
    truth, not_yet_high = y[test].astype(int), X.q[test] <= threshold

    crossings = (q > threshold) & (q.shift(1) <= threshold)
    crossing_days = [
        c for c in crossings[TEST_FIRST_DAY:][crossings[TEST_FIRST_DAY:]].index
        if c - pd.Timedelta(days=2) >= pd.Timestamp(TEST_FIRST_DAY)
    ]

    def warned(p: pd.Series) -> int:
        # A crossing counts as warned if the day before or two days before warned while flow was not yet high.
        return sum(
            any(p.get(c - pd.Timedelta(days=k), 0) == 1 and q[c - pd.Timedelta(days=k)] <= threshold for k in (1, 2))
            for c in crossing_days
        )

    return {
        "positive_days": int(truth.sum()),
        "model": _counts(truth, pred),
        "persistence": _counts(truth, persistence),
        "model_not_yet_high": _counts(truth, pred, not_yet_high),
        "persistence_not_yet_high": _counts(truth, persistence, not_yet_high),
        "crossings": len(crossing_days),
        "model_crossings_warned": warned(pred),
        "persistence_crossings_warned": warned(persistence),
        "average_precision_model": float(average_precision_score(truth, prob)),
        "average_precision_discharge": float(average_precision_score(truth, X.q[test])),
    }


def train(history: pd.DataFrame | None = None) -> HighFlowModel:
    """Fit on 2000-2017 and evaluate on 2018-2025 (same split and settings as experiments/high_flow_model.py)."""
    history = load_history() if history is None else history
    q, rain = history["river_discharge_m3s"], history["rain_mm"]
    threshold = float(q[:THRESHOLD_FIT_END].quantile(THRESHOLD_QUANTILE))
    X, y = make_features(q, rain), make_target(q, threshold)
    ok = X.notna().all(axis=1) & y.notna()
    fit = ok & (X.index <= TRAIN_LAST_DAY)
    estimator = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X[fit], y[fit])
    return HighFlowModel(estimator, threshold, evaluate(estimator, q, rain, threshold))


def predict_latest(model: HighFlowModel, discharge: dict[date, float], rain: dict[date, float], today: date) -> HighFlowPrediction:
    """Score the most recent day (today or earlier) that both series cover, using at least a week of history."""
    q = pd.Series(discharge, dtype=float).sort_index()
    r = pd.Series(rain, dtype=float).sort_index()
    both = q.index.intersection(r.index)
    both = both[both <= today]
    if len(both) < MIN_HISTORY_DAYS:
        raise ValueError("Need at least a week of daily rain and discharge to score the model")
    days = pd.date_range(both.min(), both.max(), freq="D").date
    if len(days) != len(both):
        raise ValueError("Daily rain or discharge has gaps in the last days")
    q, r = q.loc[list(days)], r.loc[list(days)]
    X = make_features(q, r).iloc[[-1]]
    if X.isna().any(axis=None):
        raise ValueError("Not enough recent values to build the model inputs")
    prob = float(model.estimator.predict_proba(X)[0, 1])
    now = float(q.iloc[-1])
    return HighFlowPrediction(
        day=both.max(), discharge=now, threshold=model.threshold, probability=prob,
        warn=prob >= WARN_PROBABILITY, above_now=now > model.threshold,
    )
