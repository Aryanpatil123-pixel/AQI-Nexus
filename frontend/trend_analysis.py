from __future__ import annotations

from pathlib import Path
import json

import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import seaborn as sns
import numpy as np
import streamlit as st

from backend.cams_data import (
    CITIES, HOURLY_PATH, FORECAST_PATH, METADATA_PATH,
    sync_maharashtra_data, load_hourly_data
)
from backend.data_processor import build_daily_cams_data
from backend.forecasting import forecast_city_2027, apply_scenario
from frontend.sample_data import get_sample_data
from frontend.charts import style_chart

POLLUTANTS = ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"]
SEASON_MAP = {
    12: "Winter", 1: "Winter", 2: "Winter",
    3: "Summer", 4: "Summer", 5: "Summer",
    6: "Monsoon", 7: "Monsoon", 8: "Monsoon", 9: "Monsoon",
    10: "Post-Monsoon", 11: "Post-Monsoon"
}
SEASON_ORDER = ["Winter", "Summer", "Monsoon", "Post-Monsoon"]
TIME_BUCKETS = {
    "Morning (05:00–11:59)": (5, 11),
    "Afternoon (12:00–16:59)": (12, 16),
    "Evening (17:00–20:59)": (17, 20),
    "Night (21:00–04:59)": (21, 4),
}


def section_header(title, subtitle=""):
    st.markdown(
        f"""
        <div style="border-left:4px solid #22D3EE;padding-left:15px;margin:22px 0 16px 0;">
          <h2 style="color:#22D3EE;margin:0;">{title}</h2>
          <p style="color:#8BAABD;margin-top:5px;">{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def _read_hourly(path: str, modified: float) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["Timestamp"])
    if not frame.empty and isinstance(frame["Timestamp"].dtype, pd.DatetimeTZDtype):
        frame["Timestamp"] = frame["Timestamp"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    return frame


@st.cache_data(show_spinner=False)
def _read_legacy() -> pd.DataFrame:
    frame = get_sample_data().copy()
    if not frame.empty:
        frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
    return frame


def _load_local_hourly(forecast=False):
    path = FORECAST_PATH if forecast else HOURLY_PATH
    if not path.exists():
        return pd.DataFrame()
    return _read_hourly(str(path), path.stat().st_mtime)


def _add_season(frame):
    result = frame.copy()
    result["Date"] = pd.to_datetime(result["Date"], errors="coerce")
    result["Season"] = result["Date"].dt.month.map(SEASON_MAP)
    return result


def _filter_time_of_day(hourly, selected_bucket):
    if hourly.empty or selected_bucket == "All day":
        return hourly.copy()
    start_hour, end_hour = TIME_BUCKETS[selected_bucket]
    frame = hourly.copy()
    hours = frame["Timestamp"].dt.hour
    if start_hour <= end_hour:
        return frame[(hours >= start_hour) & (hours <= end_hour)]
    return frame[(hours >= start_hour) | (hours <= end_hour)]


def _aqi_color_category(value):
    if pd.isna(value):
        return "Insufficient Data"
    if value <= 50:
        return "Good"
    if value <= 100:
        return "Satisfactory"
    if value <= 200:
        return "Moderate"
    if value <= 300:
        return "Poor"
    if value <= 400:
        return "Very Poor"
    return "Severe"


def _metric_row(data):
    valid = data.dropna(subset=["AQI"])
    if valid.empty:
        st.info("No valid AQI estimates are available for this selection.")
        return
    a, b, c, d = st.columns(4)
    a.metric("AVERAGE AQI", f"{valid['AQI'].mean():.1f}")
    b.metric("HIGHEST AQI", f"{valid['AQI'].max():.0f}")
    bval = valid.loc[valid["AQI"].idxmax(), "Date"]
    c.metric("LOWEST AQI", f"{valid['AQI'].min():.0f}")
    d.metric("VALID DAILY RECORDS", f"{len(valid):,}")
    st.caption(f"Highest daily estimate: {pd.Timestamp(bval).strftime('%d %b %Y')}")


def _legacy_archive_tab():
    legacy = _read_legacy()
    if legacy.empty:
        st.info("The original five-city archive is not available in this project copy.")
        return
    legacy = legacy.dropna(subset=["Date", "City", "AQI"]).copy()
    section_header(
        "ORIGINAL FIVE-CITY ARCHIVE",
        "Your supplied historical dataset, retained separately from CAMS model data"
    )
    st.warning(
        "This archive contains five cities and dates through 31 December 2025. "
        "Its source and methodology are kept separate from the new Maharashtra CAMS dataset."
    )
    city = st.selectbox("ARCHIVE CITY", sorted(legacy["City"].unique()), key="legacy_trend_city")
    subset = legacy[legacy["City"] == city].sort_values("Date")
    monthly = subset.set_index("Date")["AQI"].resample("MS").mean().dropna().reset_index()
    fig = px.line(monthly, x="Date", y="AQI", markers=True, title=f"{city.upper()} — ARCHIVE MONTHLY AQI")
    st.plotly_chart(style_chart(fig), use_container_width=True)
    yearly = subset.groupby(subset["Date"].dt.year)["AQI"].agg(["mean", "min", "max", "count"]).reset_index()
    yearly.columns = ["Year", "Average AQI", "Minimum AQI", "Maximum AQI", "Records"]
    st.dataframe(yearly.round(2), use_container_width=True, hide_index=True)
    st.download_button(
        "DOWNLOAD ORIGINAL ARCHIVE CSV",
        subset.to_csv(index=False).encode("utf-8"),
        file_name=f"{city}_original_archive.csv",
        mime="text/csv",
        use_container_width=True,
    )


def _show_live_status():
    live = _load_local_hourly(forecast=True)
    if live.empty:
        st.info("Live CAMS data has not been synced yet. Use the Sync button above.")
        return
    now_local = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    if isinstance(live["Timestamp"].dtype, pd.DatetimeTZDtype):
        live["Timestamp"] = live["Timestamp"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    past = live[live["Timestamp"] <= now_local].copy()
    latest = (
        past.sort_values("Timestamp")
        .groupby("City", as_index=False)
        .tail(1)
        .sort_values("City")
    )
    section_header("LATEST CAMS MODEL CONDITIONS", "Most recent available past model timestep for each city")
    if latest.empty:
        st.info("The synced file does not yet contain a past CAMS timestep.")
        return
    cols = st.columns(3)
    for index, (_, row) in enumerate(latest.iterrows()):
        with cols[index % 3]:
            st.metric(
                row["City"],
                pd.Timestamp(row["Timestamp"]).strftime("%d %b, %H:%M"),
                "Latest model timestep"
            )
            parts = []
            for pollutant in ("PM2.5", "PM10", "NO2", "SO2", "CO", "O3"):
                value = row.get(pollutant)
                if pd.notna(value):
                    unit = "mg/m³" if pollutant == "CO" else "µg/m³"
                    parts.append(f"{pollutant}: {float(value):.1f} {unit}")
            st.caption(" | ".join(parts) if parts else "Pollutant values unavailable")

    current_daily = build_daily_cams_data(live)
    if not current_daily.empty:
        current_daily = current_daily[current_daily["Date"] <= now_local.normalize()].dropna(subset=["AQI"])
        if not current_daily.empty:
            latest_aqi = current_daily.sort_values("Date").groupby("City", as_index=False).tail(1)
            section_header("LATEST CPCB-METHOD AQI ESTIMATES", "Daily estimates calculated from available CAMS pollutant concentrations")
            cols_aqi = st.columns(3)
            for index, (_, row) in enumerate(latest_aqi.iterrows()):
                with cols_aqi[index % 3]:
                    st.metric(row["City"], f"{row['AQI']:.0f}", row["AQI Category"])
                    st.caption(f"Dominant pollutant: {row['Dominant Pollutant']}")

    future_hourly = live[live["Timestamp"] > now_local].copy()
    if not future_hourly.empty:
        short_daily = build_daily_cams_data(live)
        today = now_local.normalize()
        short_daily = short_daily[short_daily["Date"] > today]
        if not short_daily.empty:
            section_header("SHORT-RANGE CAMS AQI OUTLOOK", "Daily estimates derived from the provider's available forecast horizon")
            fig_short = px.line(
                short_daily,
                x="Date",
                y="AQI",
                color="City",
                markers=True,
                title="NEXT AVAILABLE DAYS — CAMS-BASED ESTIMATED INDIAN AQI",
            )
            st.plotly_chart(style_chart(fig_short), use_container_width=True)
            st.caption("This is the short-range CAMS model outlook, separate from the 2027 statistical forecast.")


def _dashboard_tab(hourly, daily):
    if daily.empty:
        st.warning(
            "No Maharashtra CAMS history is loaded yet. Click **SYNC CAMS DATA** above. "
            "The provider's global CAMS archive starts in August 2022; no earlier Maharashtra values are invented."
        )
        _show_live_status()
        return

    cities = [city for city in CITIES if city in set(daily["City"])]
    if not cities:
        st.warning("The local CAMS file does not yet contain the six configured cities.")
        return

    section_header("INDIVIDUAL CITY EXPLORER", "Select a Maharashtra city and explore its historical AQI pattern")
    c1, c2 = st.columns([1, 2])
    with c1:
        city = st.selectbox("SELECT MAHARASHTRA CITY", cities, index=0, key="mh_city")
    city_daily = daily[daily["City"] == city].copy().sort_values("Date")
    min_date = pd.Timestamp(city_daily["Date"].min()).date()
    max_date = pd.Timestamp(city_daily["Date"].max()).date()
    default_start = max(min_date, (pd.Timestamp(max_date) - pd.Timedelta(days=365)).date())
    with c2:
        date_range = st.date_input(
            "GLOBAL DATE RANGE",
            value=(default_start, max_date),
            min_value=min_date,
            max_value=max_date,
            key="mh_date_range"
        )
    if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
        st.info("Select both a start and end date.")
        return
    start_date, end_date = date_range
    if start_date > end_date:
        st.error("Start date must be before end date.")
        return

    city_daily = city_daily[
        city_daily["Date"].dt.date.between(start_date, end_date)
    ]
    city_daily = _add_season(city_daily)

    c3, c4 = st.columns(2)
    with c3:
        season_choice = st.selectbox("SEASON FILTER", ["All seasons"] + SEASON_ORDER, key="mh_season")
    with c4:
        time_choice = st.selectbox("TIME-OF-DAY FILTER", ["All day"] + list(TIME_BUCKETS), key="mh_time")
    if season_choice != "All seasons":
        city_daily = city_daily[city_daily["Season"] == season_choice]

    _metric_row(city_daily)
    dominant_counts = city_daily["Dominant Pollutant"].value_counts() if "Dominant Pollutant" in city_daily else pd.Series(dtype=int)
    if not dominant_counts.empty:
        st.info(f"Most frequent dominant pollutant in this selection: **{dominant_counts.index[0]}** ({int(dominant_counts.iloc[0])} valid days).")

    duration = (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days + 1
    section_header(
        "DAILY AQI TREND" if duration <= 62 else "HISTORICAL AQI TREND",
        "Daily view automatically focuses on selections of 62 days or fewer; longer ranges include monthly smoothing"
    )
    daily_plot = city_daily.dropna(subset=["AQI"]).sort_values("Date").copy()
    if not daily_plot.empty:
        daily_plot["7-Day Average"] = daily_plot["AQI"].rolling(7, min_periods=1).mean()
        daily_plot["30-Day Average"] = daily_plot["AQI"].rolling(30, min_periods=1).mean()
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=daily_plot["Date"], y=daily_plot["AQI"], mode="lines", name="Daily AQI", opacity=0.45))
        fig.add_trace(go.Scatter(x=daily_plot["Date"], y=daily_plot["7-Day Average"], mode="lines", name="7-day average"))
        fig.add_trace(go.Scatter(x=daily_plot["Date"], y=daily_plot["30-Day Average"], mode="lines", name="30-day average"))
        fig.update_layout(title=f"{city.upper()} — AQI HISTORY", xaxis_title="Date", yaxis_title="Estimated Indian AQI", hovermode="x unified")
        if duration <= 62:
            fig.update_xaxes(rangeslider_visible=True)
        st.plotly_chart(style_chart(fig), use_container_width=True)

    # Time-of-day selection applies to hourly pollutant concentration exploration.
    city_hourly = hourly[hourly["City"] == city].copy() if not hourly.empty else pd.DataFrame()
    if not city_hourly.empty:
        city_hourly = city_hourly[
            city_hourly["Timestamp"].dt.date.between(start_date, end_date)
        ]
        city_hourly = _filter_time_of_day(city_hourly, time_choice)
        if not city_hourly.empty:
            section_header("TIME-OF-DAY POLLUTANT PATTERN", "CAMS model pollutant concentrations by selected time window")
            hourly_mean = city_hourly[POLLUTANTS].mean(numeric_only=True).dropna().rename("Mean concentration").reset_index()
            hourly_mean.columns = ["Pollutant", "Mean concentration"]
            fig_time = px.bar(hourly_mean, x="Pollutant", y="Mean concentration", color="Pollutant", title=f"{city} — {time_choice}")
            st.plotly_chart(style_chart(fig_time), use_container_width=True)
        else:
            st.info("No hourly CAMS timesteps match the selected time-of-day and date filters.")
    else:
        st.info("Hourly CAMS values are unavailable; sync data to enable time-of-day analysis.")

    section_header("YEARLY AND MONTHLY COMPARISON", "Compare long-term levels and month-of-year patterns")
    monthly = (
        city_daily.dropna(subset=["AQI"])
        .assign(Year=lambda x: x["Date"].dt.year, Month=lambda x: x["Date"].dt.month)
        .groupby(["Year", "Month"], as_index=False)["AQI"].mean()
    )
    if not monthly.empty:
        monthly["Month Name"] = pd.to_datetime(monthly["Month"], format="%m").dt.strftime("%b")
        fig_month = px.line(monthly, x="Month Name", y="AQI", color="Year", markers=True, title=f"{city} — MONTHLY AQI PATTERN")
        st.plotly_chart(style_chart(fig_month), use_container_width=True)
        yearly = city_daily.groupby(city_daily["Date"].dt.year)["AQI"].agg(["mean", "min", "max", "count"]).reset_index()
        yearly.columns = ["Year", "Average AQI", "Minimum AQI", "Maximum AQI", "Valid days"]
        yearly["Previous Year AQI"] = yearly["Average AQI"].shift(1)
        yearly["AQI Change"] = yearly["Average AQI"] - yearly["Previous Year AQI"]
        yearly["Change (%)"] = yearly["Average AQI"].pct_change() * 100
        yearly["Trend"] = np.select(
            [yearly["AQI Change"] > 0, yearly["AQI Change"] < 0],
            ["Increased", "Decreased"],
            default="No Change"
        )
        yearly["Year"] = yearly["Year"].astype(str)
        st.dataframe(yearly.round(2), use_container_width=True, hide_index=True)

        year_month = (
            city_daily.assign(Year=city_daily["Date"].dt.year, Month=city_daily["Date"].dt.month)
            .pivot_table(index="Year", columns="Month", values="AQI", aggfunc="mean")
            .reindex(columns=range(1, 13))
        )
        year_month.columns = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        fig_year_month = px.imshow(
            year_month,
            text_auto=".0f",
            aspect="auto",
            color_continuous_scale="RdYlGn_r",
            title=f"{city.upper()} — YEAR / MONTH AQI HEATMAP"
        )
        st.plotly_chart(style_chart(fig_year_month), use_container_width=True)

    section_header("INDIAN SEASONAL ANALYSIS", "Winter, Summer, Monsoon and Post-Monsoon")
    seasonal = (
        _add_season(city_daily).dropna(subset=["AQI"])
        .groupby("Season")["AQI"].agg(["mean", "median", "max", "count"])
        .reindex(SEASON_ORDER).dropna().reset_index()
    )
    if not seasonal.empty:
        seasonal.columns = ["Season", "Average AQI", "Median AQI", "Maximum AQI", "Records"]
        fig_season = px.bar(seasonal, x="Season", y="Average AQI", color="Average AQI", text_auto=".1f", title="SEASON-WISE AQI")
        st.plotly_chart(style_chart(fig_season), use_container_width=True)
        st.dataframe(seasonal.round(2), use_container_width=True, hide_index=True)

    section_header("POLLUTANT TREND ANALYSIS", "Daily pollutant concentration changes over the selected period")
    available_pollutants = [p for p in POLLUTANTS if p in city_daily.columns and city_daily[p].notna().any()]
    if available_pollutants:
        selected_pollutant = st.selectbox("SELECT POLLUTANT", available_pollutants, key="mh_pollutant")
        fig_poll = px.line(city_daily, x="Date", y=selected_pollutant, title=f"{city} — {selected_pollutant} trend")
        st.plotly_chart(style_chart(fig_poll), use_container_width=True)

    section_header("POLLUTANT CORRELATION", "Pearson correlation for the selected city and date range")
    corr_data = city_daily[["AQI"] + available_pollutants].apply(pd.to_numeric, errors="coerce")
    corr = corr_data.corr()
    if not corr.empty:
        fig_corr = px.imshow(corr, text_auto=".2f", zmin=-1, zmax=1, color_continuous_scale="RdBu_r", title="AQI AND POLLUTANT CORRELATION")
        st.plotly_chart(style_chart(fig_corr), use_container_width=True)
        st.caption("Correlation indicates association, not causation.")

    if available_pollutants and not city_daily.empty:
        section_header("INDIVIDUAL POLLUTANT VS AQI", "Scatter plot with a NumPy least-squares trend line")
        scatter_pollutant = st.selectbox("CHOOSE POLLUTANT FOR AQI RELATIONSHIP", available_pollutants, key="mh_scatter_pollutant")
        scatter = city_daily[["AQI", scatter_pollutant]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(scatter) >= 2 and scatter[scatter_pollutant].nunique() >= 2:
            fig_scatter = px.scatter(
                scatter,
                x=scatter_pollutant,
                y="AQI",
                opacity=0.55,
                title=f"{scatter_pollutant} vs AQI — {city}",
                labels={scatter_pollutant: f"{scatter_pollutant} concentration", "AQI": "Estimated Indian AQI"}
            )
            slope, intercept = np.polyfit(scatter[scatter_pollutant].to_numpy(), scatter["AQI"].to_numpy(), 1)
            x_line = np.linspace(scatter[scatter_pollutant].min(), scatter[scatter_pollutant].max(), 100)
            fig_scatter.add_trace(go.Scatter(x=x_line, y=slope * x_line + intercept, mode="lines", name="Linear trend"))
            st.plotly_chart(style_chart(fig_scatter), use_container_width=True)
        else:
            st.info("Not enough distinct pollutant values for a scatter trend line.")

    section_header("DAILY AQI CALENDAR", "A date-by-date view for the latest selected year")
    if not city_daily.empty:
        calendar_years = sorted(city_daily["Date"].dt.year.unique())
        selected_year = st.selectbox("CALENDAR YEAR", calendar_years, index=len(calendar_years)-1, key="mh_calendar_year")
        cal = city_daily[city_daily["Date"].dt.year == selected_year][["Date", "AQI"]].copy()
        start = pd.Timestamp(year=int(selected_year), month=1, day=1)
        full = pd.DataFrame({"Date": pd.date_range(start, pd.Timestamp(year=int(selected_year), month=12, day=31), freq="D")})
        full = full.merge(cal, on="Date", how="left")
        full["Weekday"] = full["Date"].dt.weekday
        full["Week"] = ((full["Date"] - start).dt.days + start.weekday()) // 7
        matrix = full.pivot(index="Weekday", columns="Week", values="AQI").reindex(range(7))
        fig_cal = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], colorscale="RdYlGn_r", connectgaps=False, colorbar={"title": "AQI"}))
        fig_cal.update_layout(title=f"{city} — {selected_year} DAILY AQI CALENDAR", yaxis={"autorange": "reversed"}, height=340)
        st.plotly_chart(style_chart(fig_cal), use_container_width=True)

    section_header("EXPORT SELECTED CITY DATA", "Download the filtered daily and hourly data")
    st.download_button(
        "DOWNLOAD DAILY AQI CSV",
        city_daily.to_csv(index=False).encode("utf-8"),
        file_name=f"{city.replace(' ', '_')}_daily_AQI.csv",
        mime="text/csv",
        use_container_width=True,
    )
    if not city_hourly.empty:
        st.download_button(
            "DOWNLOAD FILTERED HOURLY CAMS CSV",
            city_hourly.to_csv(index=False).encode("utf-8"),
            file_name=f"{city.replace(' ', '_')}_hourly_CAMS.csv",
            mime="text/csv",
            use_container_width=True,
        )


def _comparison_and_rankings_tab(daily):
    if daily.empty:
        st.info("Sync CAMS data to enable six-city comparison and state rankings.")
        return
    valid = daily.dropna(subset=["AQI"]).copy()
    section_header("MAHARASHTRA CITY RANKINGS", "Rank the six cities by their latest available 7-day average AQI")
    latest_date = valid["Date"].max()
    recent = valid[valid["Date"] >= latest_date - pd.Timedelta(days=6)]
    ranking = recent.groupby("City", as_index=False)["AQI"].mean().rename(columns={"AQI": "Latest 7-day Average AQI"})
    ranking = ranking.sort_values("Latest 7-day Average AQI", ascending=True)
    ranking["Rank"] = range(1, len(ranking) + 1)
    st.dataframe(ranking[["Rank", "City", "Latest 7-day Average AQI"]].round(1), use_container_width=True, hide_index=True)
    fig_rank = px.bar(ranking.sort_values("Latest 7-day Average AQI", ascending=False), x="City", y="Latest 7-day Average AQI", color="Latest 7-day Average AQI", title="MAHARASHTRA — LATEST 7-DAY AQI RANKING")
    st.plotly_chart(style_chart(fig_rank), use_container_width=True)

    section_header("HEAD-TO-HEAD CITY COMPARISON", "Compare two cities over the same date range")
    cities = sorted(valid["City"].unique())
    if len(cities) >= 2:
        left, right = st.columns(2)
        with left:
            city_a = st.selectbox("CITY A", cities, index=0, key="compare_city_a")
        with right:
            city_b = st.selectbox("CITY B", [c for c in cities if c != city_a], index=0, key="compare_city_b")
        pair = valid[valid["City"].isin([city_a, city_b])].copy()
        monthly = pair.assign(Month=pair["Date"].dt.to_period("M").dt.to_timestamp()).groupby(["Month", "City"], as_index=False)["AQI"].mean()
        fig = px.line(monthly, x="Month", y="AQI", color="City", markers=True, title=f"{city_a} vs {city_b} — MONTHLY AQI")
        st.plotly_chart(style_chart(fig), use_container_width=True)
        st.dataframe(monthly.pivot(index="Month", columns="City", values="AQI").round(1), use_container_width=True)
    else:
        st.info("At least two cities need valid AQI records for head-to-head comparison.")


def _eda_tab(daily, city):
    if daily.empty:
        st.info("Sync CAMS data to build the EDA charts.")
        return
    valid = daily.dropna(subset=["AQI"]).copy()
    valid["Season"] = valid["Date"].dt.month.map(SEASON_MAP)
    section_header("EXPLORATORY DATA ANALYSIS", "Six Matplotlib and Seaborn charts for AQI pattern discovery")
    sns.set_theme(style="darkgrid")
    plt.rcParams.update({"figure.facecolor": "#102B3B", "axes.facecolor": "#102B3B", "axes.labelcolor": "#D2E5EC", "xtick.color": "#D2E5EC", "ytick.color": "#D2E5EC", "text.color": "#D2E5EC"})

    # 1. Monthly trend across cities
    fig, ax = plt.subplots(figsize=(11, 4))
    monthly = valid.assign(Month=valid["Date"].dt.to_period("M").dt.to_timestamp()).groupby(["Month", "City"], as_index=False)["AQI"].mean()
    sns.lineplot(data=monthly, x="Month", y="AQI", hue="City", ax=ax)
    ax.set_title("1. Monthly AQI Trend — Six Maharashtra Cities")
    ax.set_xlabel("Month"); ax.set_ylabel("Average estimated AQI")
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)

    # 2. Correlation heatmap
    fig, ax = plt.subplots(figsize=(8, 5))
    corr_cols = ["AQI"] + [p for p in POLLUTANTS if p in valid.columns]
    sns.heatmap(valid[corr_cols].corr(), annot=True, cmap="coolwarm", center=0, fmt=".2f", ax=ax)
    ax.set_title("2. AQI and Pollutant Correlation")
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)

    # 3. City distribution boxplot
    fig, ax = plt.subplots(figsize=(10, 4))
    sns.boxplot(data=valid, x="City", y="AQI", ax=ax)
    ax.set_title("3. AQI Distribution by City")
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)

    # 4. Seasonal AQI breakdown
    fig, ax = plt.subplots(figsize=(9, 4))
    sns.barplot(data=valid, x="Season", y="AQI", order=SEASON_ORDER, estimator=np.mean, errorbar=None, ax=ax)
    ax.set_title("4. Seasonal AQI Breakdown")
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)

    # 5. Pollutant concentration distributions
    pollutant_long = valid.melt(id_vars=["City"], value_vars=[p for p in POLLUTANTS if p in valid.columns], var_name="Pollutant", value_name="Concentration").dropna()
    fig, ax = plt.subplots(figsize=(10, 4))
    if not pollutant_long.empty:
        sns.boxplot(data=pollutant_long, x="Pollutant", y="Concentration", ax=ax)
    ax.set_title("5. Pollutant Concentration Distribution")
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)

    # 6. 2027 forecast
    forecast, metrics = forecast_city_2027(valid, city)
    fig, ax = plt.subplots(figsize=(10, 4))
    if not forecast.empty:
        hist = valid[valid["City"] == city].copy()
        hist_month = hist.set_index("Date")["AQI"].resample("MS").mean().dropna()
        ax.plot(hist_month.index, hist_month.values, label="Historical monthly AQI")
        ax.plot(forecast["Month"], forecast["Predicted AQI"], marker="o", label="2027 forecast")
        ax.fill_between(forecast["Month"], forecast["Lower Estimate"], forecast["Upper Estimate"], alpha=0.18, label="Indicative error band")
        ax.legend()
    ax.set_title(f"6. 2027 Monthly AQI Forecast — {city}")
    ax.set_xlabel("Month"); ax.set_ylabel("Estimated AQI")
    fig.tight_layout(); st.pyplot(fig); plt.close(fig)
    st.caption("The forecast is a statistical extrapolation, not a CAMS forecast or official CPCB prediction.")


def _forecast_tab(daily):
    section_header("2027 FUTURE AQI TREND FORECAST", "Monthly statistical forecast informed by historical patterns through the latest synced date")
    if daily.empty:
        st.info("Sync CAMS historical data first. The forecast uses the available monthly history for each city.")
        return
    cities = [c for c in CITIES if c in set(daily["City"])]
    city = st.selectbox("SELECT CITY FOR 2027 FORECAST", cities, key="forecast_city_2027")
    forecast, metrics = forecast_city_2027(daily, city)
    if forecast.empty:
        st.warning(metrics.get("error", "Not enough data for this city."))
        return

    section_header("MODEL VALIDATION", "Chronological 80/20 split — the final 20% of months are held out")
    a, b, c, d = st.columns(4)
    a.metric("R² SCORE", f"{metrics['r2']:.3f}" if pd.notna(metrics["r2"]) else "N/A")
    b.metric("MAE", f"{metrics['mae']:.2f}")
    c.metric("MSE", f"{metrics['mse']:.2f}")
    d.metric("TEST MONTHS", str(metrics["test_records"]))
    st.caption(
        f"Training: {metrics['train_records']} monthly records through {metrics['train_through']} | "
        f"Testing: {metrics['test_records']} monthly records from {metrics['test_from']}. "
        "Metrics are calculated from this dataset; they are not preset performance claims."
    )

    section_header("CUSTOM DATE-RANGE & SCENARIO ANALYZER", "Choose the 2027 period and explore an illustrative change scenario")
    c1, c2 = st.columns(2)
    with c1:
        date_range = st.date_input(
            "SELECT 2027 FORECAST DATE RANGE",
            value=(pd.Timestamp("2027-01-01").date(), pd.Timestamp("2027-12-31").date()),
            min_value=pd.Timestamp("2027-01-01").date(),
            max_value=pd.Timestamp("2027-12-31").date(),
            key="forecast_custom_range",
        )
    with c2:
        scenario = st.slider("SCENARIO ADJUSTMENT (%)", min_value=-30, max_value=30, value=0, step=5, help="Illustrative adjustment to the statistical baseline, not a causal emissions model.")
    if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
        st.info("Select both dates.")
        return
    if date_range[0] > date_range[1]:
        st.error("Start date must be before end date.")
        return

    scenario_forecast = apply_scenario(forecast, scenario)
    selected = scenario_forecast[
        scenario_forecast["Month"].dt.date.between(date_range[0].replace(day=1), date_range[1])
    ].copy()
    if selected.empty:
        st.info("No forecast months intersect the selected range.")
        return
    st.metric("SCENARIO AVERAGE AQI", f"{selected['Predicted AQI'].mean():.1f}", f"{scenario:+d}% scenario")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=selected["Month"], y=selected["Predicted AQI"], mode="lines+markers", name="Scenario forecast"))
    fig.add_trace(go.Scatter(x=selected["Month"], y=selected["Upper Estimate"], mode="lines", line={"width": 0}, showlegend=False, name="Upper estimate"))
    fig.add_trace(go.Scatter(x=selected["Month"], y=selected["Lower Estimate"], mode="lines", fill="tonexty", line={"width": 0}, name="Indicative range"))
    fig.update_layout(title=f"{city.upper()} — 2027 MONTHLY AQI FORECAST", xaxis_title="Month", yaxis_title="Predicted AQI")
    st.plotly_chart(style_chart(fig), use_container_width=True)
    st.dataframe(selected.round(1), use_container_width=True, hide_index=True)
    st.download_button(
        "DOWNLOAD 2027 FORECAST CSV",
        selected.to_csv(index=False).encode("utf-8"),
        file_name=f"{city.replace(' ', '_')}_AQI_2027_forecast.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.warning(
        "This is a long-range statistical trend estimate based on historical monthly patterns. "
        "CAMS operational air-quality forecasts cover only a short horizon (up to 7 days); "
        "the 2027 values are not live model forecasts and should not be treated as official warnings."
    )


def show_trend_analysis():
    section_header(
        "AQI NEXUS — MAHARASHTRA TREND INTELLIGENCE",
        "Six-city monitoring, historical trend analysis, current CAMS conditions and 2027 statistical forecasting"
    )
    st.markdown(
        "Focus cities: **Mumbai, Pune, Nagpur, Nashik, Chhatrapati Sambhajinagar and Kolhapur.** "
        "The original five-city archive is retained separately."
    )

    with st.expander("DATA SOURCE, AQI METHOD AND COVERAGE", expanded=False):
        st.markdown(
            """
            - **Live and historical source:** Open-Meteo Air Quality API, CAMS Global.
            - **Coverage:** Global CAMS air-quality model data is available from August 2022 onward. The sync button retrieves available data through the current date and refreshes the short-range forecast.
            - **AQI calculation:** CPCB-style pollutant sub-index interpolation and maximum valid sub-index, using the available PM2.5, PM10, NO2, SO2, CO and O3 fields.
            - **Important distinction:** These are gridded CAMS model estimates, not official CPCB CAAQMS station observations. Daily AQI is an estimate calculated from modelled pollutant concentrations.
            - **2027:** A separate scikit-learn Linear Regression model extrapolates monthly patterns. Its R², MAE and MSE are calculated using a chronological 80/20 holdout.
            """
        )
        st.latex(r"I_p = \frac{I_{HI}-I_{LO}}{B_{HI}-B_{LO}}(C_p-B_{LO})+I_{LO}")
        st.caption("CPCB methodology requires at least three pollutant sub-indices, including PM2.5 or PM10, and at least 16 hours of valid observations for a station sub-index. CAMS Global is a gridded model with coarser time steps, so this dashboard reports a CPCB-method estimate, not an official CPCB station AQI. CO and O3 use rolling 8-hour model averages.")

    c1, c2 = st.columns([1, 3])
    with c1:
        sync_clicked = st.button("↻ SYNC CAMS DATA", type="primary", use_container_width=True)
    with c2:
        if METADATA_PATH.exists():
            try:
                meta = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
                st.caption(
                    f"Last sync: {meta.get('last_sync_local_date', 'Unknown')} | "
                    f"Historical rows: {meta.get('historical_rows', 0):,} | "
                    f"Forecast rows: {meta.get('forecast_rows', 0):,}"
                )
            except Exception:
                st.caption("CAMS metadata is present.")
        else:
            st.caption("No CAMS sync has been performed in this project folder yet.")

    if sync_clicked:
        with st.spinner("Downloading CAMS Global data for six Maharashtra cities. This may take a few minutes..."):
            try:
                result = sync_maharashtra_data()
                _read_hourly.clear()
                st.cache_data.clear()
                if result["history_rows"] or result["forecast_rows"]:
                    st.success(
                        f"Sync completed. Historical rows: {result['history_rows']:,}; "
                        f"short-range forecast rows: {result['forecast_rows']:,}. "
                        f"Latest sync date: {result['last_sync']}."
                    )
                if result["errors"]:
                    st.warning("Some requests failed:\n\n" + "\n".join(result["errors"]))
                st.rerun()
            except Exception as exc:
                st.error(f"CAMS sync failed: {exc}")

    hourly = _load_local_hourly(forecast=False)
    # The historical explorer uses observations up to the current date only.
    # Future CAMS timesteps are displayed separately in the live outlook.
    daily = build_daily_cams_data(hourly) if not hourly.empty else pd.DataFrame()

    tabs = st.tabs([
        "Maharashtra Explorer",
        "City Rankings & Comparison",
        "2027 Forecast",
        "EDA Charts",
        "Original Archive"
    ])
    with tabs[0]:
        _dashboard_tab(hourly, daily)
        _show_live_status()
    with tabs[1]:
        _comparison_and_rankings_tab(daily)
    with tabs[2]:
        _forecast_tab(daily)
    with tabs[3]:
        if daily.empty:
            _eda_tab(daily, "Pune")
        else:
            eda_city = st.selectbox("EDA FORECAST CITY", sorted(daily["City"].unique()), key="eda_forecast_city")
            _eda_tab(daily, eda_city)
    with tabs[4]:
        _legacy_archive_tab()

    st.divider()
    st.markdown(
        "<div style='text-align:center;color:#8BAABD;padding:10px;'>"
        "<b style='color:#22D3EE;'>AQI NEXUS</b> · MAHARASHTRA AIR QUALITY TREND INTELLIGENCE · CAMS DATA"
        "</div>",
        unsafe_allow_html=True,
    )
