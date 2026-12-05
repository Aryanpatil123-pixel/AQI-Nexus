import pandas as pd
from pathlib import Path
import streamlit as st

CITIES = [
    "Pune",
    "Mumbai",
    "Delhi",
    "Bengaluru",
    "Chennai"
]

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "historical_pollution.csv"


@st.cache_data
def get_sample_data():
    # Loads the 10-year downloaded CSV if it exists
    if CSV_PATH.exists():
        df = pd.read_csv(CSV_PATH)
        df["Date"] = pd.to_datetime(df["Date"])
        return df

    # Fallback demo data if CSV hasn't been downloaded yet
    data = [
        ["2026-11-01", "Pune", 42, 78, 18, 9, 0.7, 24, 112],
        ["2026-11-02", "Mumbai", 57, 94, 26, 13, 0.9, 29, 145],
        ["2026-11-03", "Delhi", 82, 139, 39, 17, 1.3, 30, 207],
        ["2026-11-03", "Bengaluru", 29, 55, 13, 6, 0.4, 19, 77],
        ["2026-11-03", "Chennai", 36, 66, 16, 7, 0.6, 24, 96],
    ]

    columns = [
        "Date",
        "City",
        "PM2.5",
        "PM10",
        "NO2",
        "SO2",
        "CO",
        "O3",
        "AQI"
    ]

    df = pd.DataFrame(data, columns=columns)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


def get_cities():
    return CITIES.copy()