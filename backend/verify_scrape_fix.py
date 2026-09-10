import asyncio
from datetime import datetime
from app.scraper.playwright_scraper import PlaywrightScraper

async def main():
    scraper = PlaywrightScraper(task_id='verify_fix')
    text = 'SpiceJet SG-9091 05:30 DEL 02h 20m Non stop 07:50 BOM Free Seat with VISA Signature* ₹ 6,408 VIEW PRICES'
    print('AIRLINE', scraper._extract_airline(text))
    print('PRICE', scraper._extract_price(text))
    print('TIMES', scraper._extract_times(text))
    rows = await scraper.scrape(routes=[('DEL', 'BOM')], dates=[datetime.strptime('09/09/2026', '%d/%m/%Y')])
    print('RESULT_COUNT', len(rows))
    if rows:
        print('FIRST', rows[0])

asyncio.run(main())
