import plotly.express as px


CHART_TEMPLATE = "plotly_dark"


def style_chart(fig):

    fig.update_layout(
        template=CHART_TEMPLATE,
        paper_bgcolor="#102B3B",
        plot_bgcolor="#102B3B",
        font=dict(
            color="#D2E5EC",
            family="Arial"
        ),
        title_font=dict(
            color="#22D3EE",
            size=20
        ),
        margin=dict(
            l=30,
            r=30,
            t=60,
            b=30
        )
    )

    fig.update_xaxes(
        gridcolor="#244354"
    )

    fig.update_yaxes(
        gridcolor="#244354"
    )

    return fig


# AQI TREND CHART

def aqi_trend_chart(data):

    fig = px.line(
        data,
        x="Date",
        y="AQI",
        color="City",
        markers=True,
        title="AQI TREND ANALYSIS",
        color_discrete_sequence=[
            "#22D3EE",
            "#14B8A6",
            "#818CF8",
            "#F59E0B",
            "#F472B6"
        ]
    )

    return style_chart(fig)


# POLLUTANT BAR CHART

def pollutant_bar_chart(row):

    pollutants = [
        "PM2.5",
        "PM10",
        "NO2",
        "SO2",
        "CO",
        "O3"
    ]

    chart_data = {
        "Pollutant": pollutants,
        "Value": [row[p] for p in pollutants]
    }

    fig = px.bar(
        chart_data,
        x="Pollutant",
        y="Value",
        title="POLLUTANT CONCENTRATION",
        color="Value",
        color_continuous_scale=[
            "#0E7490",
            "#22D3EE"
        ],
        text_auto=".2f"
    )

    return style_chart(fig)


# CITY COMPARISON CHART

def city_comparison_chart(data):

    latest = (
        data.sort_values("Date")
        .groupby("City", as_index=False)
        .tail(1)
    )

    fig = px.bar(
        latest,
        x="City",
        y="AQI",
        color="AQI",
        title="CITY-WISE AQI COMPARISON",
        text="AQI",
        color_continuous_scale=[
            "#14B8A6",
            "#22D3EE",
            "#0E7490"
        ]
    )

    return style_chart(fig)