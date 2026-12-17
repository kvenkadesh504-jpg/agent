# Morning Weather & News Email Agent

A headless Python agent that fetches daily weather (Open-Meteo with `wttr.in` fallback), builds condition-matched precautions, pulls Top 2 International and Top 2 India news items from free RSS feeds, and sends a plain-text + HTML brief via SMTP — automated daily on GitHub Actions.

## Project Structure

- `weather_agent.py` — Headless weather, precautions, RSS news, and SMTP email script (used by GitHub Actions)
- `.github/workflows/morning-brief.yml` — GitHub Actions workflow (`6:30 AM IST` daily + manual trigger)
- `streamlit_app.py` + `app_pages/` — Local Streamlit web dashboard (`Overview`, `Weather`, `Precautions`, `News`, `Settings`, `Schedule`)
- `app_helpers.py` & `location_component.py` — Streamlit styling, `.env` helpers, and one-tap browser geolocation
- `LaunchStreamlitApp.bat` — Double-click Windows launcher for the Streamlit dashboard
- `requirements.txt` — Minimal dependencies for GitHub Actions (`requests`, `python-dotenv`)
- `requirements-dashboard.txt` — Local Streamlit dashboard dependencies
- `.env.example` — Environment variable template for local runs
- `.gitignore` — Excludes `.env`, `__pycache__/`, and virtual environments

---

## 1. Create a Gmail App Password

1. Open [myaccount.google.com](https://myaccount.google.com/) → **Security**.
2. Turn on **2-Step Verification** (required for App Passwords).
3. Go to **2-Step Verification** → **App passwords** (or search **App passwords** in Google Account).
4. Create a new App Password (e.g., `Morning Weather Agent`) and copy the 16-character code.

---

## 2. Add Secrets and Variables in GitHub

In your GitHub repository, go to **Settings** → **Secrets and variables** → **Actions**:

### Repository Secrets (**Secrets** tab)
- `SMTP_USER` — your Gmail address (e.g. `you@gmail.com`)
- `SMTP_PASSWORD` — your 16-character Gmail App Password
- `EMAIL_TO` — recipient email(s), comma-separated for multiple addresses
- `SMTP_HOST` *(optional, defaults to `smtp.gmail.com`)*
- `SMTP_PORT` *(optional, defaults to `587`; supports `465` SSL fallback)*

### Repository Variables (**Variables** tab)
- `LOCATION_NAME` — city/town name (e.g. `Coimbatore` or `Chennai`)
- `HOME_LAT` — latitude (e.g. `11.0168`)
- `HOME_LON` — longitude (e.g. `76.9558`)

---

## 3. Change the Schedule Time

GitHub Actions `cron` runs in **UTC** (IST is `UTC + 5:30`). Edit `.github/workflows/morning-brief.yml`:

```yaml
on:
  schedule:
    - cron: "0 1 * * *"  # 01:00 UTC = 6:30 AM IST
```

Examples:
- `6:00 AM IST` → `"30 0 * * *"`
- `7:00 AM IST` → `"30 1 * * *"`
- `8:00 AM IST` → `"30 2 * * *"`

*(Note: GitHub may delay scheduled runs by a few minutes during peak load.)*

---

## 4. Run Manually from GitHub Actions

1. Open the **Actions** tab in your GitHub repository.
2. Click **Morning Weather & News Brief** in the left sidebar.
3. Click **Run workflow** → **Run workflow**.

---

## 5. Local Run & Streamlit Dashboard (Optional)

- **Headless CLI:**
  ```bash
  pip install -r requirements.txt
  cp .env.example .env   # Fill in your values
  python weather_agent.py
  ```
- **Streamlit Dashboard:**
  ```bash
  pip install -r requirements-dashboard.txt
  streamlit run streamlit_app.py
  ```
  *(Or double-click `LaunchStreamlitApp.bat` on Windows.)*
