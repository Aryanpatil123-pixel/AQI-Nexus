import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path
from backend.prediction import predict_aqi

from frontend.sample_data import get_sample_data, get_cities

from frontend.charts import (
    aqi_trend_chart,
    pollutant_bar_chart,
    city_comparison_chart,
    style_chart
)

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "historical_pollution.csv"


# ==========================================
# AQI NEXUS - GLOBAL STYLING
# ==========================================

def apply_theme():

    st.markdown("""
    <style>

    .stApp {
        background-color: #071521;
        color: #E6F7FF;
    }

    [data-testid="stSidebar"] {
        background-color: #0B1E2D;
        border-right: 1px solid #16475C;
    }

    h1, h2, h3 {
        color: #22D3EE !important;
    }

    p, label {
        color: #C4DCE8;
    }

    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #102B3B, #12394B);
        border: 1px solid #176078;
        padding: 18px;
        border-radius: 12px;
    }

    [data-testid="stMetricValue"] {
        color: #22D3EE;
    }

    .stButton button {
        background: #087E9D;
        color: white;
        border: 1px solid #22D3EE;
        border-radius: 8px;
    }

    .stButton button:hover {
        background: #0AA6C8;
        color: white;
    }

    [data-testid="stDownloadButton"] button {
        background: #087E9D;
        color: white;
        border: 1px solid #22D3EE;
    }

    </style>
    """, unsafe_allow_html=True)


# ==========================================
# COMMON FUNCTIONS
# ==========================================

def is_real_data_loaded():
    return CSV_PATH.exists()


def aqi_category(aqi):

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


def section_header(title, subtitle=""):

    st.markdown(
        f"""
        <div style="
            border-left:4px solid #22D3EE;
            padding-left:15px;
            margin:25px 0 18px 0;
        ">
            <h2 style="color:#22D3EE;margin:0;">
                {title}
            </h2>
            <p style="color:#8BAABD;margin-top:5px;">
                {subtitle}
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )


def show_status_card(label, value, description):

    st.markdown(
        f"""
        <div style="
            background:linear-gradient(135deg,#102B3B,#12394B);
            border:1px solid #176078;
            border-radius:14px;
            padding:20px;
            min-height:125px;
        ">
            <p style="color:#9DBDCC;font-size:13px;">
                {label}
            </p>
            <h2 style="color:#22D3EE;margin:8px 0;">
                {value}
            </h2>
            <p style="color:#8BAABD;font-size:12px;">
                {description}
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )


def show_footer():
     st.divider()

st.html("""
    <div style="text-align:center; padding:15px;">
        <h3 style="color:#22D3EE;">AQI NEXUS</h3>
        <p style="color:#8BAABD;">
            AIR QUALITY INTELLIGENCE SYSTEM
        </p>
        <p style="font-size:11px; color:#64899B;">
            ENVIRONMENTAL MONITORING | VERSION 2.3
        </p>
    </div>
    """)

def get_latest_city_data(data):

    return (
        data.sort_values("Date")
        .groupby("City", as_index=False)
        .tail(1)
    )


def download_csv(data, filename, label):

    csv = data.to_csv(index=False).encode("utf-8")

    st.download_button(
        label=label,
        data=csv,
        file_name=filename,
        mime="text/csv",
        width="stretch"
    )


# ==========================================
# PAGE 1: OVERVIEW
# ==========================================

def show_overview():

    df = get_sample_data()
    real_mode = is_real_data_loaded()

    latest = get_latest_city_data(df)

    average_aqi = round(latest["AQI"].mean())

    highest_city = latest.loc[
        latest["AQI"].idxmax(), "City"
    ]

    section_header(
        "AQI NEXUS | OVERVIEW",
        "Air Quality Intelligence and Environmental Monitoring (2016–2025)"
    )

    if not real_mode:
        st.warning(
            "DEMO MODE: All readings are illustrative sample data."
        )

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        show_status_card(
            "CITIES MONITORED",
            f"0{len(latest)}",
            "Major Indian metro hubs"
        )

    with col2:
        show_status_card(
            "AVERAGE AQI",
            average_aqi,
            "Latest daily average" if real_mode else "Latest sample readings"
        )

    with col3:
        show_status_card(
            "HIGHEST AQI CITY",
            highest_city,
            "Peak latest reading"
        )

    with col4:
        show_status_card(
            "RECORDS LOADED",
            f"{len(df):,}",
            "10-year daily observations" if real_mode else "Sample rows"
        )

    section_header(
        "POLLUTION ANALYTICS",
        "Recent 1-year AQI trajectory and latest city comparison"
    )

    recent_cutoff = df["Date"].max() - pd.Timedelta(days=365)
    recent_df = df[df["Date"] >= recent_cutoff]

    st.plotly_chart(
        aqi_trend_chart(recent_df),
        width="stretch"
    )

    st.plotly_chart(
        city_comparison_chart(df),
        width="stretch"
    )

    section_header("CITY DATA SUMMARY")

    summary_table = latest[
        ["City", "Date", "AQI", "PM2.5",
         "PM10", "NO2", "SO2", "CO", "O3"]
    ].copy()

    for col in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]:
        summary_table[col] = summary_table[col].round(1)

    st.dataframe(
        summary_table,
        width="stretch",
        hide_index=True
    )

    download_csv(
        summary_table,
        "AQI_Overview.csv",
        "DOWNLOAD OVERVIEW REPORT"
    )

    show_footer()


# ==========================================
# PAGE 2: CITY ANALYSIS
# ==========================================

def show_city_analysis():

    df = get_sample_data()
    real_mode = is_real_data_loaded()

    section_header(
        "CITY INTELLIGENCE",
        "Detailed pollution monitoring for individual cities"
    )

    city = st.selectbox(
        "SELECT CITY",
        get_cities(),
        key="analysis_city"
    )

    city_data = df[
        df["City"] == city
    ].sort_values("Date")

    if city_data.empty:

        st.warning("No data available for this city.")

        show_footer()

        return

    # DATE FILTER

    section_header(
        "DATE RANGE FILTER",
        "Choose the period for pollution analysis"
    )

    min_date = city_data["Date"].min().date()
    max_date = city_data["Date"].max().date()

    st.caption(
        f"Available historical dates: {min_date} to {max_date}"
    )

    col1, col2 = st.columns(2)

    with col1:

        start_date = st.date_input(
            "START DATE",
            value=min_date,
            min_value=min_date,
            max_value=max_date,
            key="start_date"
        )

    with col2:

        end_date = st.date_input(
            "END DATE",
            value=max_date,
            min_value=min_date,
            max_value=max_date,
            key="end_date"
        )

    if start_date > end_date:

        st.error("Start date cannot be after end date.")

        show_footer()

        return

    filtered_data = city_data[
        (city_data["Date"].dt.date >= start_date) &
        (city_data["Date"].dt.date <= end_date)
    ]

    if filtered_data.empty:

        st.warning("No readings available in this date range.")

        show_footer()

        return

    latest = filtered_data.iloc[-1]
    unit_label = "Daily city avg (µg/m³)" if real_mode else "Sample concentration"

    # SUMMARY CARDS

    section_header(
        "AIR QUALITY SUMMARY",
        f"Reading for {city} on {latest['Date'].strftime('%d %b %Y')}"
    )

    col1, col2, col3 = st.columns(3)

    with col1:

        show_status_card(
            "AIR QUALITY INDEX",
            int(round(latest["AQI"])),
            aqi_category(int(round(latest["AQI"])))
        )

    with col2:

        show_status_card(
            "PM2.5 LEVEL",
            round(float(latest["PM2.5"]), 1),
            unit_label
        )

    with col3:

        show_status_card(
            "PM10 LEVEL",
            round(float(latest["PM10"]), 1),
            unit_label
        )

    # AQI TREND

    section_header(
        "POLLUTION TREND",
        "AQI readings for the selected period"
    )

    st.plotly_chart(
        aqi_trend_chart(filtered_data),
        width="stretch"
    )

    # POLLUTANTS

    section_header(
        "POLLUTANT DISTRIBUTION",
        "Latest pollutant readings in selected period"
    )

    st.plotly_chart(
        pollutant_bar_chart(latest),
        width="stretch"
    )

    # DATA TABLE AND DOWNLOAD

    section_header("CITY DATA RECORDS")

    display_df = filtered_data.copy()
    for col in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]:
        if col in display_df.columns:
            display_df[col] = display_df[col].round(2)

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True
    )

    download_csv(
        display_df,
        f"{city}_AQI_Data.csv",
        "DOWNLOAD CITY DATA"
    )

    show_footer()


# ==========================================
# PAGE 3: CITY COMPARISON
# ==========================================

def show_city_comparison():

    df = get_sample_data()

    section_header(
        "CITY COMPARISON",
        "Compare environmental conditions across cities"
    )

    selected = st.multiselect(
        "SELECT CITIES TO COMPARE",
        get_cities(),
        default=["Pune", "Mumbai", "Delhi"],
        key="comparison_cities"
    )

    if not selected:

        st.info("Select at least one city.")

        show_footer()

        return

    filtered = df[
        df["City"].isin(selected)
    ]

    latest = get_latest_city_data(filtered)

    section_header(
        "AQI COMPARISON",
        "Latest daily AQI readings"
    )

    st.plotly_chart(
        city_comparison_chart(filtered),
        width="stretch"
    )

    comparison_data = latest[
        ["City", "Date", "AQI", "PM2.5",
         "PM10", "NO2", "SO2", "CO", "O3"]
    ].copy()

    for col in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]:
        comparison_data[col] = comparison_data[col].round(1)

    section_header("COMPARISON TABLE")

    st.dataframe(
        comparison_data,
        width="stretch",
        hide_index=True
    )

    download_csv(
        comparison_data,
        "AQI_City_Comparison.csv",
        "DOWNLOAD COMPARISON REPORT"
    )

    best_city = latest.loc[
        latest["AQI"].idxmin(), "City"
    ]

    st.success(
        f"{best_city} has the lowest AQI "
        "among the selected cities."
    )

    show_footer()



# ==========================================
# PAGE 4: AQI PREDICTION
# ==========================================

def show_prediction():

    section_header(
        "AI PREDICTION CENTER",
        "Random Forest based Air Quality Index estimation"
    )

    st.markdown(
        "Enter pollutant concentrations to estimate "
        "the AQI using our trained machine learning model."
    )

    city = st.selectbox(
        "SELECT CITY",
        get_cities(),
        key="prediction_city"
    )

    section_header(
        "POLLUTANT INPUTS",
        "Enter the concentration values"
    )

    col1, col2 = st.columns(2)

    with col1:

        pm25 = st.number_input(
            "PM2.5 (µg/m³)",
            min_value=0.0,
            value=50.0,
            step=1.0
        )

        pm10 = st.number_input(
            "PM10 (µg/m³)",
            min_value=0.0,
            value=80.0,
            step=1.0
        )

        no2 = st.number_input(
            "NO2 (µg/m³)",
            min_value=0.0,
            value=20.0,
            step=1.0
        )

    with col2:

        so2 = st.number_input(
            "SO2 (µg/m³)",
            min_value=0.0,
            value=10.0,
            step=1.0
        )

        co = st.number_input(
            "CO (mg/m³)",
            min_value=0.0,
            value=1.0,
            step=0.1
        )

        o3 = st.number_input(
            "O3 (µg/m³)",
            min_value=0.0,
            value=25.0,
            step=1.0
        )

    st.divider()

    if st.button(
        "GENERATE AQI ESTIMATE",
        width="stretch"
    ):

        pollutant_values = {
            "PM2.5": pm25,
            "PM10": pm10,
            "NO2": no2,
            "SO2": so2,
            "CO": co,
            "O3": o3
        }

        try:

            predicted_aqi = predict_aqi(
                city,
                pollutant_values
            )

            category = aqi_category(predicted_aqi)

            section_header(
                "PREDICTION RESULTS",
                "Random Forest model output"
            )

            col1, col2 = st.columns(2)

            with col1:
                show_status_card(
                    "ESTIMATED AQI",
                    predicted_aqi,
                    "Machine learning estimate"
                )

            with col2:
                show_status_card(
                    "AIR QUALITY CATEGORY",
                    category,
                    "Based on the project's AQI categories"
                )

            if predicted_aqi <= 50:
                st.success("Air quality category: Good.")

            elif predicted_aqi <= 100:
                st.info("Air quality category: Satisfactory.")

            elif predicted_aqi <= 200:
                st.warning("Air quality category: Moderate.")

            else:
                st.error(
                    "Air quality category: "
                    + category
                )

        except FileNotFoundError:
            st.error(
                "Trained model not found. "
                "Please train the model first."
            )

        except Exception as e:
            st.error(f"Prediction failed: {e}")

    st.caption(
        "Note: This model estimates AQI from entered pollutant "
        "concentrations. It does not forecast future AQI. "
        "Results are estimates, not official CPCB readings."
    )

    show_footer()

# ==========================================
# PAGE 5: ABOUT
# ==========================================


def show_about():

    section_header(
        "ABOUT AQI NEXUS",
        "Maharashtra Air Quality Trend Analysis and Forecasting"
    )

    st.markdown("""
### 🌍 Project Overview

AQI Nexus is an environmental data analysis application for exploring
historical air quality, comparing cities, examining pollutant patterns
and generating transparent statistical AQI forecasts.

### 🏙️ Maharashtra Focus Cities

- Mumbai
- Pune
- Nagpur
- Nashik
- Chhatrapati Sambhajinagar
- Kolhapur

### 🔬 Pollutants Monitored

- PM2.5 and PM10
- Nitrogen Dioxide (NO2)
- Sulphur Dioxide (SO2)
- Carbon Monoxide (CO)
- Ozone (O3)

### 📊 Trend and Forecast Features

- Daily, monthly, yearly and seasonal AQI analysis
- Time-of-day pollutant exploration
- City rankings and head-to-head comparison
- CPCB-method sub-index estimates and dominant pollutant
- CAMS short-range outlook and 2027 statistical forecast
- Model validation using chronological 80/20 testing
- Matplotlib and Seaborn exploratory data analysis

### ⚙️ Technologies Used

Python, Streamlit, Pandas, NumPy, Plotly, Matplotlib, Seaborn,
Scikit-learn and the Open-Meteo Air Quality API.

### 📚 Data and Methodology

The original 2016–2025 five-city archive is retained separately.
The Maharashtra dashboard syncs available CAMS Global data from
August 2022 onward. CAMS values are gridded model estimates, not
official CPCB monitoring-station observations.

Sources:
- [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
- [CPCB National AQI methodology](https://app.cpcbccr.com/ccr_docs/FINAL-REPORT_AQI_.pdf)
    """)

    show_footer()



# ==========================================
# INITIALIZE THEME
# ==========================================

apply_theme()