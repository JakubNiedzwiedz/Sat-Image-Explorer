from __future__ import annotations

from typing import Iterable

import pandas as pd
import requests

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "cloud_cover",
    "shortwave_radiation",
]


def fetch_hourly_weather(lat: float, lon: float, start_date: str, end_date: str) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": "auto",
    }
    response = requests.get(OPEN_METEO_ARCHIVE_URL, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()

    hourly = data.get("hourly", {})
    if not hourly or "time" not in hourly:
        return pd.DataFrame()

    df = pd.DataFrame(hourly)
    df["time"] = pd.to_datetime(df["time"])
    df["date"] = df["time"].dt.strftime("%Y-%m-%d")
    return df


def aggregate_weather_by_date(weather_hourly: pd.DataFrame) -> pd.DataFrame:
    if weather_hourly.empty:
        return pd.DataFrame()

    grouped = weather_hourly.groupby("date", as_index=False).agg(
        temp_mean_c=("temperature_2m", "mean"),
        humidity_mean_pct=("relative_humidity_2m", "mean"),
        precipitation_sum_mm=("precipitation", "sum"),
        weather_cloud_mean_pct=("cloud_cover", "mean"),
        shortwave_radiation_sum=("shortwave_radiation", "sum"),
    )
    return grouped


def attach_weather_to_scenes(scenes: pd.DataFrame, lat: float, lon: float) -> pd.DataFrame:
    if scenes.empty or "date" not in scenes.columns:
        return scenes

    start_date = scenes["date"].min()
    end_date = scenes["date"].max()
    weather_hourly = fetch_hourly_weather(lat, lon, start_date, end_date)
    weather_daily = aggregate_weather_by_date(weather_hourly)

    if weather_daily.empty:
        return scenes

    return scenes.merge(weather_daily, on="date", how="left")
