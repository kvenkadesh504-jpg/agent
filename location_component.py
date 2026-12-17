"""Streamlit Custom Component v2 for one-tap browser geolocation."""

from typing import Any, Callable, Optional

import streamlit as st

_HTML = """
<div class="loc-wrap">
  <button id="loc-btn" type="button" class="loc-btn">Tap for my current location</button>
  <div id="loc-msg" class="loc-msg" aria-live="polite"></div>
</div>
"""

_CSS = """
.loc-wrap {
  font-family: var(--st-font);
  font-size: var(--st-base-font-size);
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
}
.loc-btn {
  width: 100%;
  padding: 0.45rem 0.75rem;
  border-radius: var(--st-button-radius, 10px);
  border: 1px solid var(--st-border-color, #5B3C5C);
  background: var(--st-secondary-background-color, #261C28);
  color: var(--st-text-color, #F5EFF6);
  font-family: inherit;
  font-size: inherit;
  font-weight: 500;
  cursor: pointer;
  text-align: center;
  transition: border-color 0.15s ease, opacity 0.15s ease;
}
.loc-btn:hover:not(:disabled) {
  border-color: var(--st-primary-color, #774D78);
}
.loc-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}
.loc-msg {
  font-size: 0.8em;
  color: var(--st-red-text-color, #AF8EB1);
  min-height: 0;
}
"""

_JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const btn = parentElement.querySelector("#loc-btn");
  const msg = parentElement.querySelector("#loc-msg");
  if (!btn || !msg) return;

  const idleLabel = (data && data.label) || "Tap for my current location";
  if (!btn.disabled) {
    btn.textContent = idleLabel;
  }

  btn.onclick = () => {
    msg.textContent = "";
    if (!navigator.geolocation) {
      const errText = "Browser geolocation is not supported here.";
      msg.textContent = errText;
      setTriggerValue("geo_error", errText);
      return;
    }

    btn.disabled = true;
    btn.textContent = "Getting location...";

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        btn.disabled = false;
        btn.textContent = idleLabel;
        setTriggerValue("coords", {
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
          accuracy: Math.round(pos.coords.accuracy || 0),
        });
      },
      (err) => {
        btn.disabled = false;
        btn.textContent = idleLabel;
        let reason = "Could not get browser location.";
        if (err && err.code === 1) {
          reason = "Location permission denied. Allow it in browser or search a city below.";
        } else if (err && err.code === 3) {
          reason = "Location request timed out. Try again or search a city below.";
        }
        msg.textContent = reason;
        setTriggerValue("geo_error", reason);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  };
}
"""

_LOCATION_BUTTON = st.components.v2.component(
    "browser_geolocation_button",
    html=_HTML,
    css=_CSS,
    js=_JS,
)


def browser_location_button(
    label: str = "Tap for my current location",
    *,
    key: str = "browser_location_btn",
    on_coords_change: Optional[Callable[[], None]] = None,
    on_geo_error_change: Optional[Callable[[], None]] = None,
) -> Any:
    """Render a one-tap button that fetches the user's current browser coordinates."""
    if on_coords_change is None:
        on_coords_change = lambda: None
    if on_geo_error_change is None:
        on_geo_error_change = lambda: None

    return _LOCATION_BUTTON(
        data={"label": label},
        key=key,
        on_coords_change=on_coords_change,
        on_geo_error_change=on_geo_error_change,
    )
