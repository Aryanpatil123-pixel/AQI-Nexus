
import requests
import pandas as pd
from io import StringIO

API_URL = "https://airquality.xkdr.org/v1/measurements"

# Public demonstration API key
API_KEY = "aqi_demo_wbf92Qx21zX-Wa_Tg8Dx1nXe"

POLLUTANTS = ["PM2.5", "PM10", "NO2", "SO2", "CO", "Ozone"]


def fetch_city_data(city, start_date, end_date):
    """Fetch daily pollutant readings for one city."""

    params = [
        ("city", city),
        *[("parameter", pollutant) for pollutant in POLLUTANTS],
        ("start", start_date),
        ("end", end_date),
        ("agg", "daily"),
        ("format", "csv")
    ]

    headers = {
        "Authorization": f"Bearer {API_KEY}"
    }

    response = requests.get(
        API_URL,
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    if not response.text.strip():
        return pd.DataFrame()

    df = pd.read_csv(StringIO(response.text))

    if df.empty:
        return df

    # Standardise column names and dates
    df["Date"] = pd.to_datetime(df["period_start"]).dt.date
    df["City"] = city
    df["Pollutant"] = df["parameter_name"].replace({
        "Ozone": "O3"
    })

    # Combine readings from different monitoring stations.
    # n represents the number of observations at each station.
    df["weighted_value"] = df["mean"] * df["n"]

    daily = (
        df.groupby(["Date", "City", "Pollutant"])
        .agg(
            weighted_total=("weighted_value", "sum"),
            observation_count=("n", "sum")
        )
        .reset_index()
    )

    daily["Value"] = (
        daily["weighted_total"] / daily["observation_count"]
    )

    return daily[["Date", "City", "Pollutant", "Value"]]

from pathlib import Path


CITIES = ["Pune", "Mumbai", "Delhi", "Bengaluru", "Chennai"]


def fetch_cities_data(start_date, end_date, cities=CITIES):
    """Fetch and combine data for multiple cities."""

    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date)

    all_data = []

    # Split the date range into monthly requests to stay
    # comfortably below the demo API's row limit.
    months = pd.date_range(
        start=start,
        end=end,
        freq="MS"
    )

    for city in cities:
        print(f"\nFetching data for {city}...")

        for month in months:
            month_start = max(start, month)
            month_end = min(
                end,
                month + pd.offsets.MonthEnd(0)
            )

            print(f"  {month_start.date()} to {month_end.date()}")

            city_data = fetch_city_data(
                city,
                month_start.strftime("%Y-%m-%d"),
                month_end.strftime("%Y-%m-%d")
            )

            if not city_data.empty:
                all_data.append(city_data)

    if not all_data:
        return pd.DataFrame()

    return pd.concat(all_data, ignore_index=True)


def save_historical_data(data):
    """Save long-format historical pollution data."""

    if data.empty:
        print("No data available to save.")
        return

    output_folder = Path("data")
    output_folder.mkdir(exist_ok=True)

    output_path = output_folder / "historical_pollution_long.csv"

    data.to_csv(output_path, index=False)

    print(f"\nSaved {len(data)} rows to {output_path}")
