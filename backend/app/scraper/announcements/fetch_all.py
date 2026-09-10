from app.scraper.announcements.rss_source import fetch_rss_source
from app.scraper.announcements.newsapi_source import fetch_newsapi_source

def fetch_all_sources(sources: list) -> list:
    all_results = []
    for source in sources:
        try:
            if source["type"] == "rss":
                items = fetch_rss_source(source)
            elif source["type"] == "newsapi":
                items = fetch_newsapi_source(source)
            else:
                print(f"[WARN] Unknown source type: {source['type']}")
                continue

            print(f"[INFO] Fetched {len(items)} items from {source['name']}")
            all_results.extend(items)

        except Exception as e:
            # one broken source should never take down the others
            print(f"[ERROR] Source {source['name']} failed: {e}")
            continue

    return all_results