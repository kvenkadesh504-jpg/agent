"""Free RSS news fetching and XML parsing for International and India feeds."""

import html
import logging
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple

from weather import _fetch_text

logger = logging.getLogger(__name__)

INTERNATIONAL_NEWS_FEEDS: List[Tuple[str, str]] = [
    ("BBC World News", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
]

INDIA_NEWS_FEEDS: List[Tuple[str, str]] = [
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"),
    ("NDTV", "https://feeds.feedburner.com/ndtvnews-india-news"),
]


def _clean_text(raw: str, max_len: int = 0) -> str:
    """Strip HTML tags, decode entities, normalize whitespace, and truncate cleanly."""
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    normalized = re.sub(r"\s+", " ", no_tags).strip()
    if max_len > 0 and len(normalized) > max_len:
        cut = normalized[: max_len - 3].rsplit(" ", 1)[0].rstrip(".,;:")
        if len(cut) < max_len // 2:
            cut = normalized[: max_len - 3].strip()
        return f"{cut}..."
    return normalized


def _strip_ns(tag: str) -> str:
    """Return local XML tag name without namespace prefix."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _parse_rss_items(
    xml_text: str, source_name: str, limit: int = 2
) -> List[Dict[str, str]]:
    """Parse up to `limit` items from an RSS 2.0 or Atom XML string."""
    root = ET.fromstring(xml_text)
    items: List[Dict[str, str]] = []

    rss_items = root.findall(".//item")
    if rss_items:
        for item in rss_items:
            title = _clean_text(item.findtext("title") or "")
            summary = _clean_text(
                item.findtext("description") or item.findtext("summary") or "",
                max_len=160,
            )
            link = (item.findtext("link") or "").strip()
            if title and link.startswith(("http://", "https://")):
                items.append(
                    {
                        "title": title,
                        "summary": summary or "Read the full story at the link.",
                        "source": source_name,
                        "link": link,
                    }
                )
            if len(items) >= limit:
                break
        return items

    for elem in root.iter():
        if _strip_ns(elem.tag) != "entry":
            continue
        title = ""
        summary = ""
        link = ""
        for child in elem:
            local = _strip_ns(child.tag)
            if local == "title" and child.text:
                title = _clean_text(child.text)
            elif local in {"summary", "content"} and child.text and not summary:
                summary = _clean_text(child.text, max_len=160)
            elif local == "link":
                href = (child.attrib.get("href") or child.text or "").strip()
                if href.startswith(("http://", "https://")) and not link:
                    link = href
        if title and link:
            items.append(
                {
                    "title": title,
                    "summary": summary or "Read the full story at the link.",
                    "source": source_name,
                    "link": link,
                }
            )
        if len(items) >= limit:
            break

    return items


def fetch_news_section(
    feeds: List[Tuple[str, str]], limit: int = 2
) -> List[Dict[str, str]]:
    """Fetch top `limit` news items, trying fallback RSS feeds cleanly."""
    for source_name, url in feeds:
        try:
            xml_text = _fetch_text(url, None, f"{source_name} RSS", retries=2)
            items = _parse_rss_items(xml_text, source_name, limit=limit)
            if items:
                return items
            logger.warning("%s RSS returned 0 items. Trying next feed...", source_name)
        except Exception as exc:
            logger.warning(
                "Could not load %s RSS (%s). Trying next feed...", source_name, exc
            )
    return []


def fetch_all_news() -> Dict[str, List[Dict[str, str]]]:
    """Fetch Top 2 International and Top 2 India news items without ever crashing."""
    return {
        "international": fetch_news_section(INTERNATIONAL_NEWS_FEEDS, limit=2),
        "india": fetch_news_section(INDIA_NEWS_FEEDS, limit=2),
    }
