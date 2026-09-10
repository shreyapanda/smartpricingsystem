import asyncio
from playwright.async_api import async_playwright
from app.scraper.playwright_scraper import PlaywrightScraper

URL = "https://www.makemytrip.com/flight/search?itinerary=DEL-BOM-09/09/2026&tripType=O&paxType=A-1_C-0_I-0&intl=false&cabinClass=E"

async def main():
    scraper = PlaywrightScraper(task_id='verification')
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page(
            viewport={"width": 1440, "height": 1000},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
        )
        await page.goto(URL, wait_until="domcontentloaded", timeout=120000)
        await page.wait_for_timeout(6000)

        selectors = [
            "div.fli-list",
            "div.listingCard",
            "div[class*='flightCard']",
            "div[class*='flight-card']",
            "[data-testid*='flight']",
            "article[class*='flight']",
            "div[role='listitem']",
        ]
        for selector in selectors:
            try:
                count = await page.locator(selector).count()
                print(f"SELECTOR {selector}: {count}")
            except Exception as exc:
                print(f"SELECTOR {selector}: ERROR {exc}")

        locator = page.locator("div[class*='flightCard']")
        print(f"TOTAL_CARDS={locator.count()}")
        for idx in range(min(3, await locator.count())):
            text = await locator.nth(idx).inner_text()
            print('---CARD', idx, '---')
            print(text[:600])
            print('AIRLINE', scraper._extract_airline(text))
            print('PRICE', scraper._extract_price(text))
            print('TIMES', scraper._extract_times(text))

        await browser.close()

asyncio.run(main())
