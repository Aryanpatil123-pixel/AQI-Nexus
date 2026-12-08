
import streamlit as st

from frontend.ui import (
    show_overview,
    show_city_analysis,
    show_city_comparison,
    show_prediction,
    show_about
)

from frontend.trend_analysis import show_trend_analysis


# ----------------------------------
# PAGE CONFIGURATION
# ----------------------------------

st.set_page_config(
    page_title="AQI Nexus | Air Intelligence",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ----------------------------------
# FUTURISTIC CYAN THEME
# ----------------------------------

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --cyan: #22D3EE;
    --teal: #14B8A6;
    --navy: #071522;
    --card: #102B3B;
    --text: #E6F4F7;
}

.stApp {
    background: #071522;
    color: #E6F4F7;
    font-family: 'Inter', sans-serif;
}

[data-testid="stAppViewContainer"] {
    background: #071522;
}

[data-testid="stMain"] {
    background: #071522;
}

[data-testid="stHeader"] {
    background: rgba(7, 21, 34, 0.95);
}

[data-testid="stSidebar"] {
    background: #0B2030;
    border-right: 1px solid #164457;
}

[data-testid="stSidebar"] h1 {
    color: #22D3EE;
    font-weight: 800;
}

h1, h2, h3 {
    color: #22D3EE !important;
    font-weight: 700 !important;
}

p, label, li {
    color: #D2E5EC;
}

[data-testid="stMetric"] {
    background: #102B3B;
    border: 1px solid #164D60;
    padding: 20px;
    border-radius: 14px;
    box-shadow: 0 4px 15px rgba(34, 211, 238, 0.06);
}

[data-testid="stMetricLabel"] {
    color: #9DBDCC !important;
}

[data-testid="stMetricValue"] {
    color: #22D3EE !important;
    font-weight: 800;
}

[data-testid="stSelectbox"] > div > div,
[data-testid="stMultiSelect"] > div > div {
    background: #102B3B;
    border-color: #176078;
    border-radius: 9px;
    color: #E6F4F7;
}

.stButton > button {
    background: #0E7490;
    color: white;
    border: 1px solid #22D3EE;
    border-radius: 9px;
    padding: 10px 22px;
    font-weight: 600;
    transition: 0.3s;
}

.stButton > button:hover {
    background: #22D3EE;
    color: #071522;
    border-color: #22D3EE;
    box-shadow: 0 0 15px rgba(34, 211, 238, 0.35);
}

[data-testid="stSidebar"] [data-testid="stRadio"] label {
    color: #C4DDE6;
}

[data-testid="stExpander"] {
    background: #102B3B;
    border: 1px solid #164D60;
    border-radius: 12px;
}

[data-testid="stDataFrame"] {
    border: 1px solid #164D60;
    border-radius: 12px;
    overflow: hidden;
}

[data-testid="stAlert"] {
    border-radius: 10px;
}

hr {
    border-color: #164457;
}

[data-testid="stPlotlyChart"] {
    background: #102B3B;
    border: 1px solid #164D60;
    border-radius: 14px;
    padding: 10px;
}

</style>
""", unsafe_allow_html=True)


# ----------------------------------
# SIDEBAR
# ----------------------------------

st.sidebar.title("🌐 AQI NEXUS")

st.sidebar.caption(
    "AIR QUALITY INTELLIGENCE"
)

st.sidebar.divider()

page = st.sidebar.radio(
    "SYSTEM NAVIGATION",
    [
        "Overview",
        "AQI Trend Analysis",
        "City Analysis",
        "Compare Cities",
        "AQI Prediction",
        "About"
    ]
)

st.sidebar.divider()

st.sidebar.caption(
    "SYSTEM STATUS"
)

st.sidebar.markdown(
    """
    <div style="
        background:#102B3B;
        border:1px solid #14B8A6;
        color:#22D3EE;
        padding:10px 14px;
        border-radius:8px;
        font-weight:600;
        font-size:13px;
        margin-bottom:10px;
    ">
        ● Frontend Online (Maharashtra CAMS + Archive)
    </div>
    """,
    unsafe_allow_html=True
)

st.sidebar.caption(
    "AQI NEXUS | VERSION 3.0"
)


# ----------------------------------
# PAGE NAVIGATION
# ----------------------------------

if page == "Overview":
    show_overview()

elif page == "AQI Trend Analysis":
    show_trend_analysis()

elif page == "City Analysis":
    show_city_analysis()

elif page == "Compare Cities":
    show_city_comparison()

elif page == "AQI Prediction":
    show_prediction()

elif page == "About":
    show_about()
