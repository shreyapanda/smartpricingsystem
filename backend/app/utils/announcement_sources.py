import os
from dotenv import load_dotenv

load_dotenv()

NEWSAPI_KEY = os.getenv("NEWSAPI_KEY")

ANNOUNCEMENT_SOURCES = [
    {
        "name": "Google News - IndiGo",
        "type": "rss",
        "url": "https://news.google.com/rss/search?q=IndiGo+airlines&hl=en-IN&gl=IN&ceid=IN:en"
    },
    {
        "name": "NewsAPI - IndiGo",
        "type": "newsapi",
        "query": "IndiGo airlines",
        "api_key": NEWSAPI_KEY
    },
]