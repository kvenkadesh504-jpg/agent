"""Unit tests for RSS and Atom news fetching and parsing."""

from unittest.mock import patch

import news

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>World Feed</title>
    <item>
      <title>Global Summit Opens &amp; Focuses on Clean Energy</title>
      <description>&lt;p&gt;Leaders from 40 nations gathered today to discuss grid storage, solar targets, and cross-border power sharing in a marathon opening session expected to continue through the weekend.&lt;/p&gt;</description>
      <link>https://example.com/news/1</link>
    </item>
    <item>
      <title>Ocean Research Vessel Maps Deep Trench</title>
      <description>Scientists published new sonar findings after a three-week survey.</description>
      <link>https://example.com/news/2</link>
    </item>
    <item>
      <title>Third Item Ignored</title>
      <description>Should not appear when limit=2.</description>
      <link>https://example.com/news/3</link>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>India Atom Feed</title>
  <entry>
    <title>Metro Rail Phase Opens</title>
    <summary>Commuters gain a faster East-West link starting tomorrow morning.</summary>
    <link href="https://example.com/india/1" />
  </entry>
</feed>
"""


def test_parse_rss_strips_html_and_truncates() -> None:
    items = news._parse_rss_items(SAMPLE_RSS, "BBC World News", limit=2)
    assert len(items) == 2
    assert items[0]["title"] == "Global Summit Opens & Focuses on Clean Energy"
    assert items[0]["source"] == "BBC World News"
    assert len(items[0]["summary"]) <= 160
    assert "<p>" not in items[0]["summary"]
    assert items[0]["link"] == "https://example.com/news/1"


def test_parse_atom_feed() -> None:
    items = news._parse_rss_items(SAMPLE_ATOM, "The Hindu", limit=2)
    assert len(items) == 1
    assert items[0]["title"] == "Metro Rail Phase Opens"
    assert items[0]["link"] == "https://example.com/india/1"


def test_fetch_news_section_falls_back_and_never_crashes() -> None:
    feeds = [
        ("Primary", "https://example.com/primary.xml"),
        ("Fallback", "https://example.com/fallback.xml"),
    ]
    with patch("news._fetch_text", side_effect=[RuntimeError("down"), SAMPLE_RSS]):
        items = news.fetch_news_section(feeds, limit=2)
    assert len(items) == 2
    assert items[0]["source"] == "Fallback"

    with patch("news._fetch_text", side_effect=RuntimeError("all down")):
        assert news.fetch_news_section(feeds, limit=2) == []
