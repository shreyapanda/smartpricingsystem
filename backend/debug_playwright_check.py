import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from playwright.async_api import async_playwright
from app.scraper.playwright_scraper import PlaywrightScraper

async def main():
    scraper = PlaywrightScraper(task_id='debug_check')
    url = 'https://www.makemytrip.com/flight/search?itinerary=DEL-BOM-09/09/2026&tripType=O&paxType=A-1_C-0_I-0&intl=false&cabinClass=E'
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36', locale='en-IN', timezone_id='Asia/Kolkata', viewport={'width': 1440, 'height': 1000})
        page = await context.new_page()
        await page.goto(url, timeout=120000, wait_until='domcontentloaded')
        await page.wait_for_timeout(5000)

        selectors = [
            'div.fli-list', 'div.listingCard', "div[class*='flightCard']", "div[class*='flight-card']",
            '[data-testid*="flight"]', 'div[class*="listing"]', 'article[class*="flight"]', 'div[role="listitem"]'
        ]
        for sel in selectors:
            count = await page.locator(sel).count()
            print('SELECTOR', sel, 'COUNT', count)

        for idx in range(5):
            try:
                el = page.locator("div[class*='flightCard']").nth(idx)
                text = await el.inner_text()
                print('CARD', idx, text[:200])
                print('AIRLINE', scraper._extract_airline(text))
                print('PRICE', scraper._extract_price(text))
                print('TIMES', scraper._extract_times(text))
            except Exception as e:
                print('CARD_ERR', idx, e)

        await page.screenshot(path='tmp_debug_mmt.png', full_page=True)
        await browser.close()

asyncio.run(main())
