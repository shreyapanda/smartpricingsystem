import requests
import uuid
from datetime import datetime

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
        results.append({
            "id": str(uuid.uuid4()),
            "source": source["name"],
            "title": article.get("title"),
            "url": article.get("url"),
            "published": article.get("publishedAt", ""),
            "raw_text": article.get("description") or "",
            "scraped_at": datetime.now()
        })
    return results