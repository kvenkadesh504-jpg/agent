"""Settings page: Gmail SMTP and target location configuration in .env."""

import streamlit as st

import app_helpers

values = app_helpers.get_form_values()

saved_msg = st.session_state.pop("settings_saved_msg", None)
if saved_msg:
    st.success(saved_msg, title="Saved")

if not app_helpers.is_smtp_configured(app_helpers.load_env_dict()):
    st.info(
        "Enter your Gmail address, 16-character App Password, and recipient email.",
        icon=":material/mail:",
        title="Email setup required",
    )

with st.form("settings_form"):
    st.subheader("Email (Gmail SMTP)", anchor=False)
    col1, col2 = st.columns([2, 1])
    smtp_host = col1.text_input("SMTP host", value=values.get("SMTP_HOST", "smtp.gmail.com"))
    smtp_port = col2.text_input("Port", value=values.get("SMTP_PORT", "587"))

    e1, e2 = st.columns(2)
    smtp_user = e1.text_input(
        "Sender Gmail",
        value=values.get("SMTP_USER", ""),
        placeholder="you@gmail.com",
    )
    smtp_password = e2.text_input(
        "Gmail App Password",
        value=values.get("SMTP_PASSWORD", ""),
        type="password",
        placeholder="16-character App Password",
    )
    email_to = st.text_input(
        "Recipient(s)",
        value=values.get("EMAIL_TO", ""),
        placeholder="you@gmail.com, other@gmail.com",
    )

    st.divider()
    st.subheader("Location", anchor=False)
    l1, l2, l3 = st.columns(3)
    location_name = l1.text_input(
        "Location name", value=values.get("LOCATION_NAME", ""), placeholder="Coimbatore"
    )
    home_lat = l2.text_input(
        "Latitude", value=values.get("HOME_LAT", ""), placeholder="11.0168"
    )
    home_lon = l3.text_input(
        "Longitude", value=values.get("HOME_LON", ""), placeholder="76.9558"
    )

    submitted = st.form_submit_button(
        "Save settings",
        icon=":material/save:",
        type="primary",
    )

if submitted:
    updated = {
        "SMTP_HOST": smtp_host.strip() or "smtp.gmail.com",
        "SMTP_PORT": smtp_port.strip() or "587",
        "SMTP_USER": smtp_user.strip(),
        "SMTP_PASSWORD": smtp_password.strip(),
        "EMAIL_TO": email_to.strip(),
        "LOCATION_NAME": location_name.strip(),
        "HOME_LAT": home_lat.strip(),
        "HOME_LON": home_lon.strip(),
    }
    try:
        app_helpers.values_to_agent_config(updated)
        app_helpers.save_env_dict(updated)
        st.session_state.settings_saved_msg = "Settings saved."
        app_helpers.clear_brief_cache()
        st.rerun()
    except Exception as exc:
        st.error(str(exc), title="Invalid settings")
