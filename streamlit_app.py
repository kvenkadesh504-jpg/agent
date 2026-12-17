"""Streamlit multipage entrypoint for the Morning Weather & News Agent."""

import streamlit as st

import app_helpers
from app_helpers import apply_modern_style

st.set_page_config(layout="wide")

apply_modern_style()

page = st.navigation(
    {
        "Brief": [
            st.Page(
                "app_pages/overview.py",
                title="Overview",
                icon=":material/dashboard:",
                help="Daily summary of weather, precautions, news highlights, and email preview.",
            ),
            st.Page(
                "app_pages/weather.py",
                title="Weather",
                icon=":material/partly_cloudy_day:",
                help="Current conditions, forecast range, rain, wind, UV, and map.",
            ),
            st.Page(
                "app_pages/precautions.py",
                title="Precautions",
                icon=":material/shield:",
                help="Condition-matched weather precautions.",
            ),
            st.Page(
                "app_pages/news.py",
                title="News",
                icon=":material/newspaper:",
                help="Top 2 International and Top 2 India news headlines.",
            ),
        ],
        "Configuration": [
            st.Page(
                "app_pages/settings.py",
                title="Settings",
                icon=":material/settings:",
                help="Gmail SMTP and location configuration in .env.",
            ),
            st.Page(
                "app_pages/schedule.py",
                title="Schedule",
                icon=":material/schedule:",
                help="Local Windows Task Scheduler timing (GitHub Actions runs automatically via cron).",
            ),
        ],
    },
    position="sidebar",
)

with st.sidebar:
    st.divider()
    if st.button(
        "Send email now",
        icon=":material/send:",
        type="primary",
        width="stretch",
        key="sidebar_send_email",
    ):
        values = app_helpers.load_env_dict()
        if not app_helpers.is_smtp_configured(values):
            st.warning(
                "Complete Gmail setup under Settings first.",
                title="Email not configured",
            )
        else:
            try:
                recipients, subject = app_helpers.send_current_brief()
                st.success(f"Sent to {recipients}", title="Email sent")
            except Exception as exc:
                st.error(str(exc), title="Send failed")

    if st.button(
        "Refresh",
        icon=":material/refresh:",
        width="stretch",
        key="sidebar_refresh",
    ):
        app_helpers.clear_brief_cache()
        st.rerun()

st.title(page.title, icon=page.icon, anchor=False)
page.run()
