# Morning Weather & News Email Agent

A modular, headless Python email agent that sends a daily **Morning Brief** with local weather stats, time-windowed precautions, and Top 2 International + Top 2 India news headlines—automated free on **GitHub Actions** and paired with an optional local **Streamlit** dashboard.

---

## Overview

- **Free APIs only (no weather/news API keys required):**
  - **Weather:** Open-Meteo (`current`, `hourly`, `daily` in `Asia/Kolkata`) with automatic `wttr.in` fallback. If both fail, the agent logs a warning and still emails your news brief with `"Weather unavailable today"`.
  - **Precautions:** Rule-based hourly time windows for umbrella decisions, midday/cloud-aware UV guidance, thunderstorms, high winds, fog, and hydration/clothing comfort.
  - **News:** Free RSS/Atom feeds — BBC World News (fallback: Al Jazeera) and The Hindu (fallback: Times of India, NDTV). Never crashes the run if feeds fail.
- **Outlook & Gmail mobile-ready HTML email:**
  - Single-line header with location, date, current temperature, and weather summary
  - Compact weather stat cards (`Temp`, `Feels like`, `Rain`, `UV`, `Wind`)
  - Short precaution pill badges with time ranges
  - News cards with headline, 1-line summary, source, and `Read more` link
  - Footer showing `Sent by Morning Brief` and the IST run timestamp
- **Reliable SMTP delivery:** STARTTLS (`587`) with SSL (`465`) fallback, Gmail App Password space cleanup, and **3 send retries with exponential backoff**.

---

## Screenshots

- **Email Brief (Outlook & Gmail Mobile):** Solid-color Plum/Lavender/Sage/Cream card layout (`#774D78`, `#AF8EB1`, `#B7D0CC`, `#F1E3C4`) featuring the one-line summary header, 5 stat cards, time-windowed precaution badges, and news cards. *(Preview locally via **Overview -> Email preview** in the Streamlit app.)*
- **Local Streamlit Dashboard (`streamlit_app.py`):** Multipage UI (`Overview`, `Weather`, `Precautions`, `News`, `Settings`, `Schedule`) with light/dark theme toggle, one-tap browser geolocation, city search, and local Windows Task Scheduler controls.

*(To add images to this repository, place captures under `docs/screenshots/` and embed them here.)*

---

## Architecture

```text
GitHub Actions (.github/workflows/morning-brief.yml) / Local CLI
                         │
                         ▼
                 weather_agent.py  (entry point + logging, exit code 0 / 1)
        ┌────────────────┼────────────────┬────────────────┐
        ▼                ▼                ▼                ▼
    config.py        weather.py        news.py      precautions.py
  (env + IST +     (Open-Meteo +     (BBC/Al Jazeera  (hourly rain/UV
   logging)         wttr.in retry)   & Hindu/TOI/NDTV) badge + ranges)
        │                │                │                │
        └────────────────┴────────┬───────┴────────────────┘
                                  ▼
                          email_builder.py  (plain-text + Outlook/Gmail HTML)
                                  │
                                  ▼
                             mailer.py      (STARTTLS 587 / SSL 465, 3x backoff)

Local Optional UI:
  streamlit_app.py ──▶ app_helpers.py + location_component.py + app_pages/*
```

---

## Setup Steps

### 1. Create a Gmail App Password

1. Open [myaccount.google.com](https://myaccount.google.com/) -> **Security**.
2. Enable **2-Step Verification**.
3. Go to **2-Step Verification** -> **App passwords** and generate a 16-character App Password (e.g. `Morning Brief`).

### 2. Configure GitHub Secrets & Variables

In your GitHub repository, open **Settings -> Secrets and variables -> Actions**:

- **Secrets:**
  - `SMTP_USER` — your Gmail address
  - `SMTP_PASSWORD` — your 16-character Gmail App Password
  - `EMAIL_TO` — recipient address(es), comma-separated
  - `SMTP_HOST` *(optional, defaults to `smtp.gmail.com`)*
  - `SMTP_PORT` *(optional, defaults to `587`)*
- **Variables:**
  - `LOCATION_NAME` — city/town name (e.g. `Coimbatore`)
  - `HOME_LAT` — latitude (e.g. `11.0168`)
  - `HOME_LON` — longitude (e.g. `76.9558`)

### 3. Customize Schedule & Run Manually

GitHub Actions `cron` uses **UTC** (`IST = UTC + 5:30`). Edit `.github/workflows/morning-brief.yml`:

```yaml
on:
  schedule:
    - cron: "0 1 * * *"  # 01:00 UTC = 6:30 AM IST
```

To test right away: open **Actions -> Morning Weather & News Brief -> Run workflow**.

### 4. Local Setup & Optional Streamlit Dashboard

```powershell
pip install -r requirements.txt
Copy-Item .env.example .env   # Fill in SMTP and location values
python weather_agent.py
```

For the local dashboard:

```powershell
pip install -r requirements-dashboard.txt
streamlit run streamlit_app.py
```

Or double-click `LaunchStreamlitApp.bat` on Windows.

### 5. Run Linter & Tests Locally

```powershell
pip install -r requirements.txt ruff pytest
ruff check .
pytest -v
```

---

## Troubleshooting

- **`Error: Missing required location environment variable(s): LOCATION_NAME, HOME_LAT, HOME_LON`**
  - Add `LOCATION_NAME`, `HOME_LAT`, and `HOME_LON` to `.env` locally or **Variables -> Actions** in GitHub.
- **`SMTP authentication failed`**
  - Use a 16-character **Gmail App Password** (not your normal Gmail login password) and make sure 2-Step Verification is enabled.
- **Email shows `"Weather unavailable today"` or `"News unavailable today"`**
  - The upstream API/RSS feed timed out after retries; the agent intentionally degrades gracefully and still sends available sections.
- **GitHub scheduled email arrives a few minutes late**
  - GitHub Actions `schedule` triggers can queue briefly during peak UTC hours (e.g. top-of-hour runs).
- **Dashboard shows old precautions or styles after an update**
  - Click **Refresh** in the Streamlit sidebar, or restart `streamlit run streamlit_app.py`.

---

## License

Released under the [MIT License](LICENSE).
