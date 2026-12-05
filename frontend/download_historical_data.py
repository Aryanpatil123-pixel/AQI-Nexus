import requests
import pandas as pd
import numpy as np
from pathlib import Path
from io import StringIO
import tomllib
import time

# =====================================
# AQI NEXUS HISTORICAL DATA DOWNLOADER
# =====================================

API_URL = "https://airquality.xkdr.org/v1/measurements"
CITIES = ["Pune", "Mumbai", "Delhi", "Bengaluru", "Chennai"]
START_YEAR = 2016
END_YEAR = 2025

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_FOLDER = ROOT_DIR / "data"
OUTPUT_FOLDER.mkdir(exist_ok=True)

# Automatically reads your API key from .streamlit/secrets.toml
secrets_path = ROOT_DIR / ".streamlit" / "secrets.toml"
with open(secrets_path, "rb") as f:
    API_KEY = tomllib.load(f)["XKDR_API_KEY"]

POLLUTANTS = ["PM2.5", "PM10", "NO2", "SO2", "CO", "Ozone"]

# Standard Indian CPCB Breakpoints: (C_low, C_high, I_low, I_high)
CPCB_BREAKPOINTS = {
    "PM2.5": [(0, 30, 0, 50), (30, 60, 51, 100), (60, 90, 101, 200), (90, 120, 201, 300), (120, 250, 301, 400), (250, 500, 401, 500)],
    "PM10":  [(0, 50, 0, 50), (50, 100, 51, 100), (100, 250, 101, 200), (250, 350, 201, 300), (350, 430, 301, 400), (430, 600, 401, 500)],
    "NO2":   [(0, 40, 0, 50), (40, 80, 51, 100), (80, 180, 101, 200), (180, 280, 201, 300), (280, 400, 301, 400), (400, 800, 401, 500)],
    "SO2":   [(0, 40, 0, 50), (40, 80, 51, 100), (80, 380, 101, 200), (380, 800, 201, 300), (800, 1600, 301, 400), (1600, 2000, 401, 500)],
    "CO":    [(0, 1.0, 0, 50), (1.0, 2.0, 51, 100), (2.0, 10.0, 101, 200), (10.0, 17.0, 201, 300), (17.0, 34.0, 301, 400), (34.0, 50.0, 401, 500)],
    "O3":    [(0, 50, 0, 50), (50, 100, 51, 100), (100, 168, 101, 200), (168, 208, 201, 300), (208, 748, 301, 400), (748, 1000, 401, 500)],
}

def calc_sub_index(val, pollutant):
    if pd.isna(val) or val < 0:
        return np.nan
    for c_lo, c_hi, i_lo, i_hi in CPCB_BREAKPOINTS[pollutant]:
        if c_lo <= val <= c_hi:
            return ((i_hi - i_lo) / (c_hi - c_lo)) * (val - c_lo) + i_lo
    return 500.0

def compute_cpcb_aqi(row):
    sub_indices = [calc_sub_index(row.get(p, np.nan), p) for p in CPCB_BREAKPOINTS]
    valid = [s for s in sub_indices if not pd.isna(s)]
    return round(max(valid)) if valid else np.nan

headers = {"Authorization": f"Bearer {API_KEY}"}
all_data = []

for city in CITIES:
    for year in range(START_YEAR, END_YEAR + 1):
        print(f"Downloading {city} - {year}...")
        params = [
            ("city", city),
            ("start", f"{year}-01-01"),
            ("end", f"{year}-12-31"),
            ("agg", "daily"),
            ("format", "csv"),
        ] + [("parameter", p) for p in POLLUTANTS]

        try:
            response = requests.get(API_URL, headers=headers, params=params, timeout=120)
            response.raise_for_status()
            if not response.text.strip():
                continue

            df = pd.read_csv(StringIO(response.text))
            if not {"period_start", "parameter_name", "mean"}.issubset(df.columns):
                continue

            df["Date"] = pd.to_datetime(df["period_start"], errors="coerce")
            df["City"] = city
            # Maps API's 'Ozone' to 'O3' so your charts and tables match
            df["Pollutant"] = df["parameter_name"].replace({"Ozone": "O3"})
            df["Value"] = pd.to_numeric(df["mean"], errors="coerce")
            df = df.dropna(subset=["Date", "Value"])
            all_data.append(df[["Date", "City", "Pollutant", "Value"]])
        except Exception as e:
            print(f"Error on {city} {year}: {e}")
        time.sleep(0.2)

if all_data:
    final_df = pd.concat(all_data, ignore_index=True).drop_duplicates()
    wide_df = final_df.pivot_table(
        index=["Date", "City"],
        columns="Pollutant",
        values="Value",
        aggfunc="mean"
    ).reset_index()
    wide_df.columns.name = None

    for col in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]:
        if col not in wide_df.columns:
            wide_df[col] = np.nan

    wide_df["AQI"] = wide_df.apply(compute_cpcb_aqi, axis=1)
    wide_df = wide_df.dropna(subset=["AQI"]).sort_values(["City", "Date"])

    out_path = OUTPUT_FOLDER / "historical_pollution.csv"
    wide_df.to_csv(out_path, index=False)
    print(f"\nDone! Saved {len(wide_df)} daily records to {out_path}")
else:
    print("No data downloaded. Double-check your key in .streamlit/secrets.toml.")