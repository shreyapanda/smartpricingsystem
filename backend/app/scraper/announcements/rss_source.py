import feedparser
import uuid
import re
from datetime import datetime

def clean_google_news_summary(raw_html: str) -> str:
    """Strip HTML tags and entities from Google News RSS summary text."""
    text = re.sub(r"<[^>]+>", "", raw_html or "")
    return text.replace("&nbsp;", " ").strip()

def fetch_rss_source(source: dict) -> list:
    feed = feedparser.parse(source["url"])
    results = []
    for entry in feed.entries:
        results.append({
            "id": str(uuid.uuid4()),
            "source": source["name"],
            "title": entry.get("title"),
            "url": entry.get("link"),
            "published": entry.get("published", ""),
            "raw_text": clean_google_news_summary(entry.get("summary", "")),
            "scraped_at": datetime.now()
        })
    return results  