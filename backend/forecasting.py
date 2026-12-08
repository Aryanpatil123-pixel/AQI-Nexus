"""Transparent monthly AQI trend forecasting using scikit-learn."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def _monthly_series(daily: pd.DataFrame, city: str) -> pd.DataFrame:
    city_df = daily[daily["City"] == city].copy()
    if city_df.empty:
        return pd.DataFrame(columns=["Month", "AQI"])
    city_df["Date"] = pd.to_datetime(city_df["Date"], errors="coerce")
    city_df["AQI"] = pd.to_numeric(city_df["AQI"], errors="coerce")
    city_df = city_df.dropna(subset=["Date", "AQI"])
    monthly = (
        city_df.set_index("Date")["AQI"]
        .resample("MS").mean()
        .dropna()
        .rename("AQI")
        .reset_index()
        .rename(columns={"Date": "Month"})
    )
    return monthly


def _feature_frame(dates: pd.Series, origin: pd.Timestamp,
                   previous_year_values: pd.Series) -> np.ndarray:
    dates = pd.to_datetime(dates)
    elapsed_months = (
        (dates.dt.year - origin.year) * 12
        + dates.dt.month - origin.month
    ).to_numpy(dtype=float)
    month = dates.dt.month.to_numpy(dtype=float)
    return np.column_stack([
        elapsed_months,
        np.sin(2 * np.pi * month / 12.0),
        np.cos(2 * np.pi * month / 12.0),
        pd.to_numeric(previous_year_values, errors="coerce").to_numpy(dtype=float),
    ])


def forecast_city_2027(daily: pd.DataFrame, city: str) -> tuple[pd.DataFrame, dict]:
    """Forecast monthly AQI for 2027 using time, seasonality and previous-year AQI.

    Evaluation uses a chronological 80/20 split. The previous-year feature is
    always drawn from the same calendar month one year earlier, avoiding a
    future-data feature leak.
    """
    monthly = _monthly_series(daily, city)
    if len(monthly) < 15:
        return pd.DataFrame(), {
            "error": "At least 15 valid monthly observations are needed to include a previous-year seasonal baseline.",
            "records": len(monthly),
        }

    monthly = monthly.sort_values("Month").reset_index(drop=True)
    origin = monthly["Month"].min()
    monthly_lookup = monthly.set_index("Month")["AQI"]

    previous_year = monthly["Month"].apply(
        lambda month: monthly_lookup.get(month - pd.DateOffset(years=1), np.nan)
    )
    usable = monthly[previous_year.notna()].copy().reset_index(drop=True)
    previous_year = previous_year[previous_year.notna()].reset_index(drop=True)

    if len(usable) < 12:
        return pd.DataFrame(), {
            "error": "Not enough matched previous-year months are available for validation.",
            "records": len(usable),
        }

    X = _feature_frame(usable["Month"], origin, previous_year)
    y = usable["AQI"].to_numpy(dtype=float)

    split = max(2, int(len(usable) * 0.8))
    split = min(split, len(usable) - 2)

    evaluation_model = LinearRegression()
    evaluation_model.fit(X[:split], y[:split])
    test_predictions = evaluation_model.predict(X[split:])
    metrics = {
        "r2": float(r2_score(y[split:], test_predictions)) if len(y[split:]) >= 2 else float("nan"),
        "mae": float(mean_absolute_error(y[split:], test_predictions)),
        "mse": float(mean_squared_error(y[split:], test_predictions)),
        "train_records": int(split),
        "test_records": int(len(y) - split),
        "observations": int(len(y)),
        "train_through": usable.loc[split - 1, "Month"].strftime("%Y-%m"),
        "test_from": usable.loc[split, "Month"].strftime("%Y-%m"),
        "method": "Scikit-learn Linear Regression using time trend, annual seasonality and previous-year same-month AQI",
    }

    model = LinearRegression()
    model.fit(X, y)

    future_dates = pd.date_range("2027-01-01", "2027-12-01", freq="MS")
    future_previous_year = pd.Series([
        monthly_lookup.get(month - pd.DateOffset(years=1), np.nan)
        for month in future_dates
    ], dtype=float)

    # If a previous-year month is absent, use the latest available monthly value.
    fallback = float(monthly["AQI"].iloc[-1])
    future_previous_year = future_previous_year.fillna(fallback)
    future_X = _feature_frame(pd.Series(future_dates), origin, future_previous_year)
    predicted = np.clip(model.predict(future_X), 0, 500)

    residuals = y[split:] - test_predictions
    spread = float(np.nanstd(residuals, ddof=1)) if len(residuals) > 1 else float(np.nanstd(residuals))
    spread = max(5.0, spread if np.isfinite(spread) else 10.0)

    result = pd.DataFrame({
        "Month": future_dates,
        "Predicted AQI": predicted,
        "Previous Year AQI": future_previous_year.to_numpy(),
        "Lower Estimate": np.clip(predicted - 1.96 * spread, 0, 500),
        "Upper Estimate": np.clip(predicted + 1.96 * spread, 0, 500),
    })
    return result, metrics


def apply_scenario(forecast: pd.DataFrame, adjustment_percent: float) -> pd.DataFrame:
    result = forecast.copy()
    factor = 1.0 + float(adjustment_percent) / 100.0
    for col in ("Predicted AQI", "Lower Estimate", "Upper Estimate"):
        result[col] = np.clip(result[col] * factor, 0, 500)
    result["Scenario Adjustment (%)"] = float(adjustment_percent)
    return result
