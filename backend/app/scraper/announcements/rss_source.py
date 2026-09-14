import feedparser
import re
from datetime import datetime

from app.scraper.announcements.id_utils import make_stable_id


def clean_google_news_summary(raw_html: str) -> str:
    """Strip HTML tags and entities from Google News RSS summary text."""
    text = re.sub(r"<[^>]+>", "", raw_html or "")
    return text.replace("&nbsp;", " ").strip()


def fetch_rss_source(source: dict) -> list:
    feed = feedparser.parse(source["url"])
    results = []
    for entry in feed.entries:
        url = entry.get("link", "")
        title = entry.get("title", "")
        results.append({
            "id": make_stable_id(url, title),
            "source": source["name"],
            "title": title,
            "url": url,
            "published": entry.get("published", ""),
            "raw_text": clean_google_news_summary(entry.get("summary", "")),
            "scraped_at": datetime.now()
        })
    return results