"""Schedule page: local Windows Task Scheduler timing (optional alongside GitHub Actions)."""

import sys
from datetime import time

import streamlit as st

import app_helpers

WEEK_DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
status = app_helpers.query_schedule_status()

with st.container(border=True):
    if "Scheduled" in status:
        st.success(status, icon=":material/check_circle:", title="Active local schedule")
    else:
        st.info(status, icon=":material/schedule:", title="Local schedule")

    col_time, col_freq = st.columns([1, 2], vertical_alignment="bottom")
    chosen_time = col_time.time_input(
        "Send time",
        value=time(6, 30),
        step=300,
        format="12h",
        key="schedule_time_input",
    )
    frequency = col_freq.segmented_control(
        "Frequency",
        ["Every day", "Weekdays (Mon–Fri)", "Custom days"],
        default="Every day",
        required=True,
        key="schedule_frequency",
    )

    selected_days = None
    if frequency == "Weekdays (Mon–Fri)":
        selected_days = ["MON", "TUE", "WED", "THU", "FRI"]
    elif frequency == "Custom days":
        selected_days = st.pills(
            "Days",
            WEEK_DAYS,
            selection_mode="multi",
            default=["MON", "TUE", "WED", "THU", "FRI"],
            key="schedule_custom_days",
        )

    time_24h = chosen_time.strftime("%H:%M") if chosen_time else "06:30"
    time_12h = chosen_time.strftime("%I:%M %p").lstrip("0") if chosen_time else "6:30 AM"

    with st.container(horizontal=True):
        if st.button(
            f"Save schedule ({time_12h})",
            icon=":material/schedule:",
            type="primary",
            disabled=(sys.platform != "win32"),
            key="schedule_create_btn",
        ):
            if frequency == "Custom days" and not selected_days:
                st.warning("Select at least one day.", title="No days selected")
            else:
                try:
                    new_status = app_helpers.register_daily_schedule(
                        schedule_time=time_24h,
                        days=selected_days,
                    )
                    st.success(new_status, title="Schedule saved")
                except Exception as exc:
                    st.error(str(exc), title="Schedule failed")

        if st.button(
            "Remove",
            icon=":material/delete:",
            disabled=(sys.platform != "win32"),
            key="schedule_remove_btn",
        ):
            try:
                new_status = app_helpers.remove_daily_schedule()
                st.info(new_status, title="Schedule removed")
            except Exception as exc:
                st.error(str(exc), title="Remove failed")
