from __future__ import annotations

import pandas as pd


def _normalize_inverse(series: pd.Series, fallback: float = 0.5) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    if values.notna().sum() == 0:
        return pd.Series([fallback] * len(series), index=series.index)
    vmin, vmax = values.min(), values.max()
    if vmin == vmax:
        return pd.Series([1.0] * len(series), index=series.index)
    return 1 - ((values - vmin) / (vmax - vmin))


def _normalize_positive(series: pd.Series, fallback: float = 0.5) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    if values.notna().sum() == 0:
        return pd.Series([fallback] * len(series), index=series.index)
    vmin, vmax = values.min(), values.max()
    if vmin == vmax:
        return pd.Series([1.0] * len(series), index=series.index)
    return (values - vmin) / (vmax - vmin)


def score_scenes(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    out = df.copy()
    cloud_score = _normalize_inverse(out.get("cloud_cover", pd.Series(index=out.index)))
    precip_score = _normalize_inverse(out.get("precipitation_sum_mm", pd.Series(index=out.index)))
    weather_cloud_score = _normalize_inverse(out.get("weather_cloud_mean_pct", pd.Series(index=out.index)))
    radiation_score = _normalize_positive(out.get("shortwave_radiation_sum", pd.Series(index=out.index)))

    out["score"] = (
        0.50 * cloud_score.fillna(0.5)
        + 0.20 * precip_score.fillna(0.5)
        + 0.15 * weather_cloud_score.fillna(0.5)
        + 0.15 * radiation_score.fillna(0.5)
    ) * 100
    out["score"] = out["score"].round(1)
    return out.sort_values("score", ascending=False).reset_index(drop=True)
