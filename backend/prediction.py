

import os
import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DATA_PATH = "data/historical_pollution.csv"
MODEL_PATH = "data/aqi_model.pkl"

POLLUTANTS = ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]

FEATURES = ["City"] + POLLUTANTS
TARGET = "AQI"


def train_model():

    df = pd.read_csv(DATA_PATH)

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

    df = df.dropna(subset=["Date", "City", TARGET])

    dates = sorted(df["Date"].unique())

    split_date = dates[int(len(dates) * 0.8)]

    train_df = df[df["Date"] < split_date]
    test_df = df[df["Date"] >= split_date]

    numeric_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="median"))
    ])

    preprocessor = ColumnTransformer([
        ("city", OneHotEncoder(handle_unknown="ignore"), ["City"]),
        ("pollutants", numeric_pipeline, POLLUTANTS)
    ])

    model = Pipeline([
        ("preprocessor", preprocessor),
        ("regressor", RandomForestRegressor(
            n_estimators=200,
            random_state=42,
            n_jobs=-1
        ))
    ])

    print("Training Random Forest model...")

    model.fit(train_df[FEATURES], train_df[TARGET])

    predictions = model.predict(test_df[FEATURES])

    mae = mean_absolute_error(test_df[TARGET], predictions)

    rmse = mean_squared_error(
        test_df[TARGET], predictions
    ) ** 0.5

    r2 = r2_score(test_df[TARGET], predictions)

    os.makedirs("data", exist_ok=True)

    joblib.dump(model, MODEL_PATH)

    print("\n========== MODEL RESULTS ==========")
    print("Training records:", len(train_df))
    print("Testing records:", len(test_df))
    print("Training through:", train_df["Date"].max().date())
    print("Testing from:", test_df["Date"].min().date())
    print(f"MAE: {mae:.2f}")
    print(f"RMSE: {rmse:.2f}")
    print(f"R2 Score: {r2:.3f}")
    print("Model saved:", MODEL_PATH)


def predict_aqi(city, pollutant_values):

    model = joblib.load(MODEL_PATH)

    input_data = {
        "City": city,
        **{
            pollutant: pollutant_values[pollutant]
            for pollutant in POLLUTANTS
        }
    }

    input_df = pd.DataFrame([input_data])

    prediction = model.predict(input_df)[0]

    return round(max(0, min(500, prediction)))


if __name__ == "__main__":
    train_model()
