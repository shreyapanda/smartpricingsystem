import asyncio
from datetime import datetime, timedelta
from app.scraper.playwright_scraper import PlaywrightScraper

async def main():
    scraper = PlaywrightScraper(task_id='tmp_debug')
    page = None
    async with scraper.__class__.__mro__[0].__dict__ if False else None:
        pass

asyncio.run(main())
