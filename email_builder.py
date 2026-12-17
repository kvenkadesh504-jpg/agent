"""Multipart plain-text and responsive Outlook/Gmail-safe HTML email builder."""

import html
from datetime import datetime
from typing import Any, Dict, List, Optional

from precautions import parse_precaution_badge


def build_subject(location_name: str, now_ist: datetime) -> str:
    """Build email subject line e.g. 'Morning Brief - Coimbatore - 17 Dec 2026'."""
    return f"Morning Brief - {location_name} - {now_ist.strftime('%d %b %Y')}"


def _format_news_plain(items: List[Dict[str, str]]) -> List[str]:
    """Format a news section as plain-text lines."""
    if not items:
        return ["News unavailable today"]
    lines: List[str] = []
    for idx, item in enumerate(items, start=1):
        lines.append(f"{idx}. {item['title']} ({item['source']})")
        lines.append(f"   {item['summary']}")
        lines.append(f"   Read more: {item['link']}")
    return lines


def build_plain_text(
    location: Dict[str, Any],
    weather: Optional[Dict[str, Any]],
    precautions: List[str],
    news: Dict[str, List[Dict[str, str]]],
    now_ist: datetime,
) -> str:
    """Render the morning brief as plain text."""
    date_str = now_ist.strftime("%d %b %Y")
    run_time_str = now_ist.strftime("%d %b %Y, %I:%M %p IST")

    if weather:
        header_summary = (
            f"{location['name']} | {date_str} | "
            f"{weather['temperature_c']}°C - {weather['condition_desc']}"
        )
        weather_lines = [
            "=== WEATHER ===",
            f"Temp:       {weather['temperature_c']}°C",
            f"Feels like: {weather['feels_like_c']}°C",
            f"Rain:       {weather['rain_prob_pct']}% ({weather['rain_mm']} mm)",
            f"UV:         {weather['uv_index_max']}",
            f"Wind:       {weather['wind_kmh']} km/h",
            f"Range:      {weather['temp_min_c']}°C - {weather['temp_max_c']}°C "
            f"(Humidity {weather['humidity_pct']}%)",
        ]
    else:
        header_summary = f"{location['name']} | {date_str} | Weather unavailable today"
        weather_lines = [
            "=== WEATHER ===",
            "Weather unavailable today",
        ]

    lines = [
        f"Morning Brief - {header_summary}",
        "",
        *weather_lines,
        "",
        "=== PRECAUTIONS ===",
    ]
    for tip in precautions:
        badge = parse_precaution_badge(tip)
        lines.append(f"- [{badge['label']} | {badge['time_range']}] {badge['detail']}")

    lines.extend(["", "=== INTERNATIONAL NEWS ==="])
    lines.extend(_format_news_plain(news.get("international", [])))

    lines.extend(["", "=== INDIA NEWS ==="])
    lines.extend(_format_news_plain(news.get("india", [])))

    lines.extend(["", f"Sent by Morning Brief | {run_time_str}"])
    return "\n".join(lines)


def _render_stat_card(label: str, value: str, width_pct: str) -> str:
    """Render a compact solid-color stat card table cell for email clients."""
    safe_label = html.escape(label)
    safe_value = html.escape(value)
    return (
        f'<td width="{width_pct}" valign="top" style="padding:4px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'bgcolor="#FAF5EA" style="background:#FAF5EA;border:1px solid #B7D0CC;border-radius:8px;">'
        '<tr><td style="padding:10px 8px;text-align:center;">'
        f'<div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.4px;color:#6E5870;">{safe_label}</div>'
        f'<div style="margin-top:4px;font-size:16px;font-weight:700;color:#2B1D2C;">{safe_value}</div>'
        "</td></tr></table></td>"
    )


def _render_weather_html(weather: Optional[Dict[str, Any]]) -> str:
    """Render Weather stat cards or an unavailable notice."""
    if not weather:
        return (
            '<div style="margin-bottom:20px;padding:12px 14px;background:#FAF5EA;'
            'border:1px solid #AF8EB1;border-radius:8px;font-size:14px;color:#2B1D2C;">'
            "Weather unavailable today"
            "</div>"
        )

    row1 = (
        _render_stat_card("Temp", f"{weather['temperature_c']}°C", "33%")
        + _render_stat_card("Feels like", f"{weather['feels_like_c']}°C", "33%")
        + _render_stat_card("Rain", f"{weather['rain_prob_pct']}% ({weather['rain_mm']} mm)", "34%")
    )
    row2 = (
        _render_stat_card("UV", f"{weather['uv_index_max']}", "50%")
        + _render_stat_card("Wind", f"{weather['wind_kmh']} km/h", "50%")
    )
    range_text = (
        f"Today's range: {weather['temp_min_c']}°C – {weather['temp_max_c']}°C "
        f"&bull; Humidity: {weather['humidity_pct']}%"
    )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="width:100%;border-collapse:collapse;">'
        f"<tr>{row1}</tr>"
        "</table>"
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="width:100%;border-collapse:collapse;margin-top:2px;">'
        f"<tr>{row2}</tr>"
        "</table>"
        f'<p style="margin:8px 0 20px 0;font-size:12px;color:#6E5870;">{range_text}</p>'
    )


def _render_precautions_html(precautions: List[str]) -> str:
    """Render precautions as short pill badges with time ranges."""
    rows: List[str] = []
    for tip in precautions:
        badge = parse_precaution_badge(tip)
        label = html.escape(badge["label"])
        time_range = html.escape(badge["time_range"])
        detail = html.escape(badge["detail"])
        rows.append(
            '<div style="margin-bottom:10px;padding:10px 12px;background:#FAF5EA;'
            'border:1px solid #B7D0CC;border-radius:8px;">'
            '<div style="margin-bottom:5px;">'
            '<span style="display:inline-block;background:#774D78;color:#FFFFFF;'
            "font-size:11px;font-weight:700;padding:2px 8px;border-radius:12px;"
            f'margin-right:6px;">{label}</span>'
            '<span style="display:inline-block;background:#F1E3C4;color:#2B1D2C;'
            "border:1px solid #AF8EB1;font-size:11px;font-weight:600;padding:2px 8px;"
            f'border-radius:12px;">{time_range}</span>'
            "</div>"
            f'<div style="font-size:13px;line-height:1.45;color:#2B1D2C;">{detail}</div>'
            "</div>"
        )
    return "".join(rows)


def _format_news_html(items: List[Dict[str, str]]) -> str:
    """Format a news section as responsive solid-color HTML cards."""
    if not items:
        return '<p style="margin:0 0 12px 0;color:#6E5870;font-size:14px;">News unavailable today</p>'
    blocks: List[str] = []
    for item in items:
        title = html.escape(item["title"])
        summary = html.escape(item["summary"])
        source = html.escape(item["source"])
        link = html.escape(item["link"], quote=True)
        blocks.append(
            '<div style="margin-bottom:10px;padding:12px;background:#FAF5EA;'
            'border:1px solid #B7D0CC;border-radius:8px;">'
            f'<p style="margin:0 0 4px 0;font-size:14px;font-weight:700;color:#2B1D2C;line-height:1.35;">{title}</p>'
            f'<p style="margin:0 0 8px 0;font-size:13px;line-height:1.4;color:#2B1D2C;">{summary}</p>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
            "<tr>"
            f'<td style="font-size:12px;color:#6E5870;">{source}</td>'
            f'<td align="right" style="font-size:12px;font-weight:700;">'
            f'<a href="{link}" style="color:#774D78;text-decoration:none;">Read more &rarr;</a>'
            "</td>"
            "</tr>"
            "</table>"
            "</div>"
        )
    return "".join(blocks)


def build_html(
    location: Dict[str, Any],
    weather: Optional[Dict[str, Any]],
    precautions: List[str],
    news: Dict[str, List[Dict[str, str]]],
    now_ist: datetime,
) -> str:
    """Render the morning brief as a responsive, Outlook/Gmail-safe solid-color HTML email."""
    loc_name = html.escape(str(location["name"]))
    date_str = html.escape(now_ist.strftime("%a, %d %b %Y"))
    run_time_str = html.escape(now_ist.strftime("%d %b %Y, %I:%M %p IST"))

    if weather:
        temp_str = html.escape(str(weather["temperature_c"]))
        desc_str = html.escape(str(weather["condition_desc"]))
        header_line = f"{loc_name} &bull; {date_str} &bull; {temp_str}&deg;C &mdash; {desc_str}"
    else:
        header_line = f"{loc_name} &bull; {date_str} &bull; Weather unavailable today"

    weather_html = _render_weather_html(weather)
    precautions_html = _render_precautions_html(precautions)
    intl_html = _format_news_html(news.get("international", []))
    india_html = _format_news_html(news.get("india", []))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Morning Brief</title>
</head>
<body style="margin:0;padding:0;background:#F1E3C4;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;color:#2B1D2C;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#F1E3C4" style="background:#F1E3C4;width:100%;">
    <tr>
      <td align="center" style="padding:18px 10px;">
        <!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" align="center"><tr><td><![endif]-->
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#FFFFFF" style="max-width:600px;width:100%;margin:0 auto;background:#FFFFFF;border-radius:12px;overflow:hidden;border:1px solid #B7D0CC;text-align:left;border-collapse:separate;">
          <tr>
            <td bgcolor="#774D78" style="background:#774D78;color:#FFFFFF;padding:18px 20px;border-bottom:4px solid #B7D0CC;">
              <h1 style="margin:0;font-size:20px;font-weight:700;color:#FFFFFF;">Morning Brief</h1>
              <p style="margin:6px 0 0 0;font-size:13px;line-height:1.4;color:#F1E3C4;">{header_line}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 20px;background:#FFFFFF;color:#2B1D2C;">
              <h2 style="margin:0 0 10px 0;font-size:15px;font-weight:700;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">Weather</h2>
              {weather_html}

              <h2 style="margin:0 0 10px 0;font-size:15px;font-weight:700;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">Precautions</h2>
              <div style="margin-bottom:18px;">
                {precautions_html}
              </div>

              <h2 style="margin:0 0 10px 0;font-size:15px;font-weight:700;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">International News</h2>
              <div style="margin-bottom:16px;">
                {intl_html}
              </div>

              <h2 style="margin:0 0 10px 0;font-size:15px;font-weight:700;color:#774D78;border-bottom:1px solid #AF8EB1;padding-bottom:6px;">India News</h2>
              <div>
                {india_html}
              </div>
            </td>
          </tr>
          <tr>
            <td bgcolor="#FAF5EA" style="background:#FAF5EA;padding:12px 20px;border-top:1px solid #B7D0CC;font-size:12px;color:#6E5870;text-align:center;">
              Sent by Morning Brief &bull; {run_time_str}
            </td>
          </tr>
        </table>
        <!--[if mso]></td></tr></table><![endif]-->
      </td>
    </tr>
  </table>
</body>
</html>"""
