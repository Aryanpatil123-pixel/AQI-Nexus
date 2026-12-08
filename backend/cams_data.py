"""Open-Meteo CAMS Global air-quality data ingestion for Maharashtra cities.

CAMS values are gridded model estimates, not CPCB monitoring-station observations.
Open-Meteo's public Air Quality API is used without an API key.
"""
from __future__ import annotations

from datetime import date, timedelta, datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import json
import time

import pandas as pd
import requests

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
HOURLY_PATH = DATA_DIR / "maharashtra_cams_hourly.csv"
FORECAST_PATH = DATA_DIR / "maharashtra_cams_forecast_hourly.csv"
METADATA_PATH = DATA_DIR / "cams_source_metadata.json"

CITIES = {
    "Mumbai": {"latitude": 19.0760, "longitude": 72.8777},
    "Pune": {"latitude": 18.5204, "longitude": 73.8567},
    "Nagpur": {"latitude": 21.1458, "longitude": 79.0882},
    "Nashik": {"latitude": 19.9975, "longitude": 73.7898},
    "Chhatrapati Sambhajinagar": {"latitude": 19.8762, "longitude": 75.3433},
    "Kolhapur": {"latitude": 16.7050, "longitude": 74.2433},
}

HOURLY_VARIABLES = [
    "pm2_5", "pm10", "nitrogen_dioxide",
    "sulphur_dioxide", "carbon_monoxide", "ozone"
]
CURRENT_VARIABLES = HOURLY_VARIABLES
COLUMN_MAP = {
    "pm2_5": "PM2.5",
    "pm10": "PM10",
    "nitrogen_dioxide": "NO2",
    "sulphur_dioxide": "SO2",
    "carbon_monoxide": "CO",
    "ozone": "O3",
}


def _request(params: dict, session: requests.Session | None = None) -> dict:
    client = session or requests
    response = client.get(API_URL, params=params, timeout=90)
    response.raise_for_status()
    payload = response.json()
    if payload.get("error"):
        raise RuntimeError(payload.get("reason", "Open-Meteo returned an API error"))
    return payload


def _hourly_frame(payload: dict, city: str) -> pd.DataFrame:
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    if not times:
        return pd.DataFrame()

    result = pd.DataFrame({"Timestamp": pd.to_datetime(times, errors="coerce")})
    for api_name, column in COLUMN_MAP.items():
        values = hourly.get(api_name)
        if values is not None:
            result[column] = values

    result["City"] = city
    for column in COLUMN_MAP.values():
        if column not in result:
            result[column] = pd.NA
        result[column] = pd.to_numeric(result[column], errors="coerce")

    # Open-Meteo reports carbon monoxide in µg/m³; CPCB breakpoints
    # for CO are expressed in mg/m³.
    result["CO"] = result["CO"] / 1000.0
    result = result.dropna(subset=["Timestamp"])
    return result[["Timestamp", "City", "PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]]


def fetch_city_history(city: str, start_date: str, end_date: str,
                       session: requests.Session | None = None) -> pd.DataFrame:
    """Fetch CAMS Global historical hourly estimates for one city."""
    if city not in CITIES:
        raise ValueError(f"Unsupported Maharashtra city: {city}")
    coords = CITIES[city]
    params = {
        **coords,
        "hourly": ",".join(HOURLY_VARIABLES),
        "start_date": start_date,
        "end_date": end_date,
        "timezone": "Asia/Kolkata",
        "domains": "cams_global",
        "cell_selection": "nearest",
    }
    payload = _request(params, session)
    return _hourly_frame(payload, city)


def fetch_city_live_forecast(city: str,
                             session: requests.Session | None = None) -> tuple[pd.DataFrame, dict]:
    """Fetch recent hourly context and the available short-range CAMS forecast."""
    if city not in CITIES:
        raise ValueError(f"Unsupported Maharashtra city: {city}")
    coords = CITIES[city]
    params = {
        **coords,
        "hourly": ",".join(HOURLY_VARIABLES),
        "current": ",".join(CURRENT_VARIABLES),
        "past_days": 2,
        "forecast_days": 7,
        "timezone": "Asia/Kolkata",
        "domains": "cams_global",
        "cell_selection": "nearest",
    }
    payload = _request(params, session)
    return _hourly_frame(payload, city), payload.get("current") or {}


def sync_maharashtra_data(start_date: str = "2022-08-01") -> dict:
    """Refresh six-city historical data through today and short-range forecast.

    Existing local data is retained if an individual city request fails.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    existing = pd.read_csv(HOURLY_PATH, parse_dates=["Timestamp"]) if HOURLY_PATH.exists() else pd.DataFrame()
    old_forecast = pd.read_csv(FORECAST_PATH, parse_dates=["Timestamp"]) if FORECAST_PATH.exists() else pd.DataFrame()

    history_frames = []
    forecast_frames = []
    errors = []
    current_summary = []
    session = requests.Session()
    session.headers.update({"User-Agent": "AQI-Nexus/3.0 (educational project)"})

    for index, city in enumerate(CITIES):
        try:
            hist = fetch_city_history(city, start_date, today, session=session)
            if not hist.empty:
                history_frames.append(hist)
        except Exception as exc:
            errors.append(f"{city} historical: {exc}")

        try:
            live, current = fetch_city_live_forecast(city, session=session)
            if not live.empty:
                forecast_frames.append(live)
            if current:
                row = {"City": city, "Current model time": current.get("time")}
                for api_name, column in COLUMN_MAP.items():
                    value = current.get(api_name)
                    if value is not None:
                        row[column] = float(value) / 1000.0 if column == "CO" else value
                current_summary.append(row)
        except Exception as exc:
            errors.append(f"{city} live/forecast: {exc}")
        if index < len(CITIES) - 1:
            time.sleep(0.15)

    new_history = pd.concat(history_frames, ignore_index=True) if history_frames else pd.DataFrame()
    if not existing.empty and not new_history.empty:
        combined_history = pd.concat([existing, new_history], ignore_index=True)
    elif not new_history.empty:
        combined_history = new_history
    else:
        combined_history = existing

    if not combined_history.empty:
        combined_history["Timestamp"] = pd.to_datetime(combined_history["Timestamp"], errors="coerce")
        combined_history = (
            combined_history.dropna(subset=["Timestamp", "City"])
            .drop_duplicates(["Timestamp", "City"], keep="last")
            .sort_values(["City", "Timestamp"])
        )
        combined_history.to_csv(HOURLY_PATH, index=False)

    new_forecast = pd.concat(forecast_frames, ignore_index=True) if forecast_frames else pd.DataFrame()
    if not old_forecast.empty and not new_forecast.empty:
        combined_forecast = pd.concat([old_forecast, new_forecast], ignore_index=True)
    elif not new_forecast.empty:
        combined_forecast = new_forecast
    else:
        combined_forecast = old_forecast

    if not combined_forecast.empty:
        combined_forecast["Timestamp"] = pd.to_datetime(combined_forecast["Timestamp"], errors="coerce")
        combined_forecast = (
            combined_forecast.dropna(subset=["Timestamp", "City"])
            .drop_duplicates(["Timestamp", "City"], keep="last")
            .sort_values(["City", "Timestamp"])
        )
        combined_forecast.to_csv(FORECAST_PATH, index=False)

    metadata = {
        "provider": "Open-Meteo Air Quality API",
        "model_domain": "CAMS Global",
        "source_url": "https://open-meteo.com/en/docs/air-quality-api",
        "historical_start_requested": start_date,
        "last_sync_local_date": today,
        "historical_rows": int(len(combined_history)) if not combined_history.empty else 0,
        "forecast_rows": int(len(combined_forecast)) if not combined_forecast.empty else 0,
        "cities": list(CITIES),
        "notes": [
            "CAMS values are gridded model estimates, not CPCB station observations.",
            "Global CAMS availability begins in August 2022; earlier Maharashtra observations are not fabricated.",
            "Forecast horizon is the short-range provider forecast, not the 2027 statistical forecast.",
            "CO is converted from µg/m³ to mg/m³ for CPCB-style sub-index calculations."
        ],
        "errors": errors,
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "history_rows": metadata["historical_rows"],
        "forecast_rows": metadata["forecast_rows"],
        "errors": errors,
        "current": current_summary,
        "last_sync": today,
    }


def load_hourly_data(forecast: bool = False) -> pd.DataFrame:
    path = FORECAST_PATH if forecast else HOURLY_PATH
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path, parse_dates=["Timestamp"])
    return df
