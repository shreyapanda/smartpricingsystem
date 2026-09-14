import requests
from datetime import datetime

from app.scraper.announcements.id_utils import make_stable_id


def fetch_newsapi_source(source: dict) -> list:
    if not source.get("api_key"):
        print(f"[WARN] No API key set for {source['name']}, skipping.")
        return []

    url = "https://newsapi.org/v2/everything"
    params = {
        "q": source["query"],
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": 100,
        "apiKey": source["api_key"]
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        articles = response.json().get("articles", [])
    except Exception as e:
        print(f"[ERROR] NewsAPI fetch failed: {e}")
        return []

    results = []
    for article in articles:
        article_url = article.get("url", "")
        title = article.get("title", "")
        results.append({
            "id": make_stable_id(article_url, title),
            "source": source["name"],
            "title": title,
            "url": article_url,
            "published": article.get("publishedAt", ""),
            "raw_text": article.get("description") or "",
            "scraped_at": datetime.now()
        })
    return results