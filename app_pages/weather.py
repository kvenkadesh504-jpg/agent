"""Weather page: focused KPI row and location map."""

import pandas as pd
import streamlit as st

import app_helpers

with st.skeleton(height=180):
    try:
        brief = app_helpers.load_brief()
    except Exception as exc:
        st.error(str(exc), title="Weather lookup failed")
        st.stop()

    loc = brief["location"]
    weather = brief["weather"]

    st.caption(f":material/location_on: {loc['name']} — {weather['condition_desc']}")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Temperature",
        f"{weather['temperature_c']}°C",
        delta=f"Feels like {weather['feels_like_c']}°C",
        delta_color="off",
        border=True,
        height="stretch",
    )
    k2.metric(
        "Today's range",
        f"{weather['temp_min_c']}°C – {weather['temp_max_c']}°C",
        delta=f"Humidity {weather['humidity_pct']}%",
        delta_color="off",
        border=True,
        height="stretch",
    )
    k3.metric(
        "Rain",
        f"{weather['rain_prob_pct']}%",
        delta=f"{weather['rain_mm']} mm expected",
        delta_color="off",
        border=True,
        height="stretch",
    )
    k4.metric(
        "Wind & UV",
        f"{weather['wind_kmh']} km/h",
        delta=f"Max UV {weather['uv_index_max']}",
        delta_color="off",
        border=True,
        height="stretch",
    )

with st.container(border=True):
    st.subheader("Location", anchor=False)
    location_df = pd.DataFrame([{"lat": loc["lat"], "lon": loc["lon"]}])
    st.map(
        location_df,
        zoom=11,
        height=280,
        alt=f"Map centered on {loc['name']} ({loc['lat']:.4f}, {loc['lon']:.4f})",
    )
