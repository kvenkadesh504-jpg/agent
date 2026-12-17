"""Overview page: KPI summary, location control, precautions, and email preview."""

import streamlit as st

import app_helpers
import location_component

with st.skeleton(height=160):
    try:
        brief = app_helpers.load_brief()
    except Exception as exc:
        st.error(str(exc), title="Unable to load brief")
        st.stop()

    loc = brief["location"]
    weather = brief["weather"]
    precautions = brief["precautions"]
    news = brief["news"]

    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(
            f":material/location_on: {loc['name']} — {brief['now_ist'].strftime('%d %b %Y, %I:%M %p IST')}"
        )
        loc_pop = st.popover(
            "Change location",
            icon=":material/edit_location_alt:",
            on_change="rerun",
            key="overview_loc_popover",
        )
        if loc_pop.open:
            with loc_pop:
                geo_result = location_component.browser_location_button(
                    label="Tap for my current location",
                    key="overview_browser_geo",
                )
                if geo_result.coords:
                    lat = float(geo_result.coords["lat"])
                    lon = float(geo_result.coords["lon"])
                    city_name = app_helpers.reverse_geocode_city(lat, lon)
                    app_helpers.save_pinned_location(city_name, lat, lon)
                    st.rerun()

                city_query = st.text_input(
                    "Search city or town",
                    placeholder="e.g., Coimbatore, Chennai, Madurai",
                    key="overview_city_query",
                )
                if city_query.strip():
                    try:
                        matches = app_helpers.search_cities(city_query)
                    except Exception as exc:
                        st.error(str(exc), title="Search failed")
                        matches = []
                    if matches:
                        idx = st.selectbox(
                            "Select location",
                            options=list(range(len(matches))),
                            format_func=lambda i: matches[i]["label"],
                            key="overview_city_choice",
                        )
                        if st.button(
                            "Apply",
                            type="primary",
                            width="stretch",
                            key="overview_apply_city",
                        ):
                            chosen = matches[idx]
                            app_helpers.save_pinned_location(
                                chosen["name"], chosen["lat"], chosen["lon"]
                            )
                            st.rerun()
                    else:
                        st.caption("No matches found.")

    intl_count = len(news.get("international", []))
    india_count = len(news.get("india", []))

    c1, c2, c3 = st.columns(3)
    c1.metric(
        "Weather",
        f"{weather['temperature_c']}°C",
        delta=f"{weather['condition_desc']} (feels like {weather['feels_like_c']}°C)",
        delta_color="off",
        border=True,
        height="stretch",
    )
    c2.metric(
        "Rain & UV",
        f"{weather['rain_prob_pct']}% ({weather['rain_mm']} mm)",
        delta=f"Max UV {weather['uv_index_max']}",
        delta_color="off",
        border=True,
        height="stretch",
    )
    c3.metric(
        "News headlines",
        f"{intl_count + india_count} stories",
        delta=f"{intl_count} International • {india_count} India",
        delta_color="off",
        border=True,
        height="stretch",
    )

with st.container(border=True):
    st.subheader("Key precautions", anchor=False)
    for tip in precautions:
        if tip == "No special precautions needed.":
            st.success(tip, icon=":material/check_circle:")
        else:
            st.markdown(f":material/check_circle: {tip}")

email_preview = st.expander("Email preview", icon=":material/mail:", on_change="rerun")
if email_preview.open:
    with email_preview:
        preview_mode = st.segmented_control(
            "Format",
            ["Formatted email", "Plain text"],
            default="Formatted email",
            key="overview_preview_mode",
            label_visibility="collapsed",
        )
        st.caption(f"Subject: {brief['subject']}")
        if preview_mode == "Plain text":
            st.code(brief["plain_body"], language=None)
        else:
            st.iframe(
                brief["html_body"],
                height=460,
                alt="Formatted HTML preview of the morning weather and news email",
            )
