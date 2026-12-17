"""Precautions page: concise, condition-matched safety checklist."""

import streamlit as st

import app_helpers

with st.skeleton(height=160):
    try:
        brief = app_helpers.load_brief()
    except Exception as exc:
        st.error(str(exc), title="Could not load precautions")
        st.stop()

    loc = brief["location"]
    weather = brief["weather"]
    precautions = brief["precautions"]

    st.caption(
        f":material/location_on: {loc['name']} — {weather['condition_desc']}, {weather['temperature_c']}°C"
    )

    with st.container(border=True):
        st.subheader("Weather precautions", anchor=False)
        for tip in precautions:
            if tip == "No special precautions needed.":
                st.success(tip, icon=":material/check_circle:")
            else:
                st.markdown(f":material/check_circle: {tip}")
