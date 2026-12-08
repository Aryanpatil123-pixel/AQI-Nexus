
import pandas as pd

# CPCB concentration and AQI breakpoint ranges.
# CO is measured in mg/m3; other pollutants in µg/m3.
BREAKPOINTS = {
    "PM2.5": [
        (0, 30, 0, 50),
        (30, 60, 50, 100),
        (60, 90, 100, 200),
        (90, 120, 200, 300),
        (120, 250, 300, 400),
        (250, 500, 400, 500)
    ],
    "PM10": [
        (0, 50, 0, 50),
        (50, 100, 50, 100),
        (100, 250, 100, 200),
        (250, 350, 200, 300),
        (350, 430, 300, 400),
        (430, 500, 400, 500)
    ],
    "NO2": [
        (0, 40, 0, 50),
        (40, 80, 50, 100),
        (80, 180, 100, 200),
        (180, 280, 200, 300),
        (280, 400, 300, 400),
        (400, 1000, 400, 500)
    ],
    "SO2": [
        (0, 40, 0, 50),
        (40, 80, 50, 100),
        (80, 380, 100, 200),
        (380, 800, 200, 300),
        (800, 1600, 300, 400),
        (1600, 2000, 400, 500)
    ],
    "CO": [
        (0, 1, 0, 50),
        (1, 2, 50, 100),
        (2, 10, 100, 200),
        (10, 17, 200, 300),
        (17, 34, 300, 400),
        (34, 50, 400, 500)
    ],
    "O3": [
        (0, 50, 0, 50),
        (50, 100, 50, 100),
        (100, 168, 100, 200),
        (168, 208, 200, 300),
        (208, 748, 300, 400),
        (748, 1000, 400, 500)
    ]
}


def calculate_sub_index(value, pollutant):
    """Calculate the AQI sub-index for one pollutant."""

    if pd.isna(value) or pollutant not in BREAKPOINTS:
        return None

    value = float(value)

    if value < 0:
        return None

    ranges = BREAKPOINTS[pollutant]

    for low, high, index_low, index_high in ranges:
        if low <= value <= high:
            sub_index = (
                (index_high - index_low) /
                (high - low)
            ) * (value - low) + index_low

            return round(sub_index)

    if value > ranges[-1][1]:
        return 500

    return None


def calculate_aqi(row):
    """Calculate estimated AQI from available pollutant readings."""

    sub_indices = []

    for pollutant in BREAKPOINTS:
        if pollutant in row:
            sub_index = calculate_sub_index(
                row[pollutant],
                pollutant
            )

            if sub_index is not None:
                sub_indices.append((pollutant, sub_index))

    # At least 3 pollutants must be available,
    # including PM2.5 or PM10.
    available = [p for p, _ in sub_indices]

    if len(available) < 3:
        return None

    if not any(p in available for p in ["PM2.5", "PM10"]):
        return None

    return max(index for _, index in sub_indices)


def aqi_category(aqi):
    """Convert AQI value into its category."""

    if pd.isna(aqi):
        return "Insufficient Data"

    if aqi <= 50:
        return "Good"
    elif aqi <= 100:
        return "Satisfactory"
    elif aqi <= 200:
        return "Moderate"
    elif aqi <= 300:
        return "Poor"
    elif aqi <= 400:
        return "Very Poor"
    else:
        return "Severe"


def process_data(df):
    """Convert long-format readings into city-wise daily data."""

    if df.empty:
        return pd.DataFrame()

    # Convert pollutant rows into separate columns.
    processed = df.pivot_table(
        index=["Date", "City"],
        columns="Pollutant",
        values="Value",
        aggfunc="mean"
    ).reset_index()

    processed.columns.name = None

    # Calculate estimated AQI for every city and date.
    processed["AQI"] = processed.apply(
        calculate_aqi,
        axis=1
    )

    processed["AQI Category"] = processed["AQI"].apply(
        aqi_category
    )

    return processed.sort_values(
        ["Date", "City"]
    ).reset_index(drop=True)


def save_processed_data(df, filepath="data/historical_pollution.csv"):
    """Save processed data as a CSV file."""

    df.to_csv(filepath, index=False)
    print(f"Processed data saved to {filepath}")


def calculate_aqi_details(row):
    """Return CPCB-method sub-indices, overall estimate and dominant pollutant.

    This applies the Indian breakpoint interpolation to available daily
    concentrations. It is an estimate when inputs are CAMS model data.
    """
    details = {}
    for pollutant in BREAKPOINTS:
        value = row.get(pollutant)
        sub_index = calculate_sub_index(value, pollutant)
        if sub_index is not None:
            details[f"{pollutant} Sub-Index"] = sub_index

    valid = {
        pollutant: details[f"{pollutant} Sub-Index"]
        for pollutant in BREAKPOINTS
        if f"{pollutant} Sub-Index" in details
    }

    has_particulate = any(p in valid for p in ("PM2.5", "PM10"))
    if len(valid) < 3 or not has_particulate:
        details["AQI"] = None
        details["Dominant Pollutant"] = "Insufficient Data"
        details["AQI Category"] = "Insufficient Data"
        return details

    dominant = max(valid, key=valid.get)
    aqi = int(round(valid[dominant]))
    details["AQI"] = min(500, max(0, aqi))
    details["Dominant Pollutant"] = dominant
    details["AQI Category"] = aqi_category(details["AQI"])
    return details


def build_daily_cams_data(hourly_df):
    """Aggregate CAMS timesteps to daily pollutant inputs and AQI estimates.

    PM2.5, PM10, NO2 and SO2 use daily means. CO and O3 use the maximum
    available rolling 8-hour mean, matching the CPCB averaging convention
    as closely as the provider's temporal resolution permits.
    """
    import pandas as pd

    if hourly_df is None or hourly_df.empty:
        return pd.DataFrame()

    frame = hourly_df.copy()
    frame["Timestamp"] = pd.to_datetime(frame["Timestamp"], errors="coerce")
    if isinstance(frame["Timestamp"].dtype, pd.DatetimeTZDtype):
        frame["Timestamp"] = frame["Timestamp"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    frame = frame.dropna(subset=["Timestamp", "City"])
    numeric = list(BREAKPOINTS)
    for col in numeric:
        if col in frame:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        else:
            frame[col] = pd.NA

    daily_parts = []
    for city, city_frame in frame.groupby("City"):
        city_frame = city_frame.sort_values("Timestamp").set_index("Timestamp")
        # Rolling 8-hour means; CAMS global output may be 3-hourly.
        rolling_8h = pd.DataFrame(index=city_frame.index)
        for pollutant in ("CO", "O3"):
            rolling_8h[pollutant] = city_frame[pollutant].rolling(
                "8h", min_periods=2
            ).mean()

        day = pd.DataFrame(index=city_frame.resample("D").size().index)
        for pollutant in ("PM2.5", "PM10", "NO2", "SO2"):
            day[pollutant] = city_frame[pollutant].resample("D").mean()
        for pollutant in ("CO", "O3"):
            day[pollutant] = rolling_8h[pollutant].resample("D").max()

        day = day.reset_index(names="Date")
        day["City"] = city
        details = day.apply(calculate_aqi_details, axis=1, result_type="expand")
        day = pd.concat([day.reset_index(drop=True), details.reset_index(drop=True)], axis=1)
        daily_parts.append(day)

    if not daily_parts:
        return pd.DataFrame()
    return (
        pd.concat(daily_parts, ignore_index=True)
        .sort_values(["Date", "City"])
        .reset_index(drop=True)
    )
