import pandas as pd

from floodsense import sentinel


def test_scenes_are_sorted_and_flagged():
    df = sentinel.load_scenes()
    assert df["date"].is_monotonic_increasing
    assert len(df) == 322
    assert set(df.loc[df["full_coverage"], "orbit"]) == {41}
    assert df["water_share_percent"].between(0, 100).all()


def test_outlier_rule_flags_sudden_drop():
    rows = [{"date": pd.Timestamp("2016-01-01") + pd.Timedelta(days=12 * i), "orbit": 41,
             "pass": "ASCENDING", "coverage_percent": 100.0, "land_km2": 3000.0, "water_km2": 900.0}
            for i in range(9)]
    rows[4]["water_km2"] = 100.0
    df = pd.DataFrame(rows)
    df["possible_outlier"] = sentinel._flag_outliers(df)
    assert df["possible_outlier"].tolist() == [False] * 4 + [True] + [False] * 4


def test_correlation_with_discharge_is_positive_for_matching_series():
    days = pd.date_range("2016-01-01", periods=30, freq="D")
    discharge = pd.Series(range(30), index=days, dtype=float)
    water = pd.Series(range(30), index=days, dtype=float) * 10
    out = sentinel.correlate_with_discharge(water, discharge)
    assert out["n"] == 30 and out["spearman"] > 0.99
