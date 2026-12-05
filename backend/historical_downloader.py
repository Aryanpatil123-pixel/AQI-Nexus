
import time
import pandas as pd

from backend.data_fetcher import fetch_city_data
from backend.data_processor import process_data, save_processed_data


CITIES = ["Pune", "Mumbai", "Delhi", "Bengaluru", "Chennai"]

START_YEAR = 2024
END_YEAR = 2024


def download_historical_data():
    all_data = []

    # Download one month at a time to keep API requests manageable.
    months = pd.date_range(
        start=f"{START_YEAR}-01-01",
        end=f"{END_YEAR}-12-01",
        freq="MS"
    )

    for month in months:
        start_date = month.strftime("%Y-%m-%d")
        end_date = (month + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")

        print(f"\n{'=' * 45}")
        print(f"Downloading: {month.strftime('%B %Y')}")
        print(f"{'=' * 45}")

        for city in CITIES:
            try:
                print(f"\nFetching {city}...")

                city_data = fetch_city_data(
                    city,
                    start_date,
                    end_date
                )

                if not city_data.empty:
                    all_data.append(city_data)
                    print(f"Received {len(city_data)} records.")
                else:
                    print(f"No data available for {city}.")

            except Exception as error:
                print(f"Could not fetch {city}: {error}")

            time.sleep(0.2)

    if not all_data:
        print("\nNo historical data was downloaded.")
        return

    # Combine all downloaded months and cities.
    long_data = pd.concat(all_data, ignore_index=True)

    long_data = (
        long_data
        .drop_duplicates(
            subset=["Date", "City", "Pollutant"]
        )
        .sort_values(["Date", "City", "Pollutant"])
        .reset_index(drop=True)
    )

    # Save the original pollutant readings.
    long_data.to_csv(
        "data/historical_pollution_long.csv",
        index=False
    )

    # Convert pollutant readings into city-wise daily records.
    processed_data = process_data(long_data)

    save_processed_data(processed_data)

    print("\n========== DOWNLOAD COMPLETE ==========")
    print("Raw data shape:", long_data.shape)
    print("Processed data shape:", processed_data.shape)

    print("\nRecords per city:")
    print(processed_data.groupby("City").size())

    print("\nSaved files:")
    print("1. data/historical_pollution_long.csv")
    print("2. data/historical_pollution.csv")


if __name__ == "__main__":
    download_historical_data()
