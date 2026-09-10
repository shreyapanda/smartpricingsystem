"""
Test script for PlaywrightScraper with MakeMyTrip
Run from backend directory: python test_playwright.py
"""

import asyncio
from app.scraper.playwright_scraper import PlaywrightScraper
from datetime import datetime, timedelta
import json

async def test_playwright_scraper():
    """Test the PlaywrightScraper"""
    
    print("\n" + "=" * 80)
    print("PLAYWRIGHT SCRAPER TEST (MakeMyTrip)")
    print("=" * 80)
    
    scraper = PlaywrightScraper(task_id="test_playwright")
    
    # Test configuration
    routes = [("DEL", "BOM")]  # Delhi to Mumbai
    start_date = datetime.now() + timedelta(days=5)
    end_date = start_date + timedelta(days=2)
    
    travel_dates = []
    current = start_date
    while current <= end_date:
        travel_dates.append(current)
        current += timedelta(days=1)
    
    print(f"\nTest Configuration:")
    print(f"  Routes: {routes}")
    print(f"  Dates: {', '.join(d.strftime('%d-%m-%Y') for d in travel_dates)}")
    print(f"  Task ID: test_playwright")
    print(f"\nStarting scraper...")
    print("-" * 80)
    
    try:
        flights = await scraper.scrape(
            routes=routes,
            airlines=None,  # All airlines
            dates=travel_dates
        )
        
        print(f"\n✅ Scraping completed!")
        print(f"📊 Found {len(flights)} flights\n")
        
        if flights:
            # Show sample data
            print("Sample Flight Data:")
            print("-" * 80)
            for idx, flight in enumerate(flights[:3]):  # Show first 3
                print(f"\nFlight {idx + 1}:")
                print(f"  Airline: {flight.get('airline')}")
                print(f"  Route: {flight.get('origin')} -> {flight.get('destination')}")
                print(f"  Date: {flight.get('date')}")
                print(f"  Time: {flight.get('departure_time')} - {flight.get('arrival_time')}")
                print(f"  Price: ₹{flight.get('price')}")
                print(f"  URL: {flight.get('booking_url')}")
            
            if len(flights) > 3:
                print(f"\n... and {len(flights) - 3} more flights")
            
            # Export to Excel
            print("\n" + "-" * 80)
            print("Exporting to Excel...")
            filepath = scraper.export_to_excel(flights, "test_playwright_mmt")
            print(f"✅ Excel file created: {filepath}")
            
            # Show statistics
            print("\n" + "-" * 80)
            print("Statistics:")
            print(f"  Total flights scraped: {len(flights)}")
            
            airlines = {}
            for flight in flights:
                airline = flight.get('airline')
                airlines[airline] = airlines.get(airline, 0) + 1
            
            print(f"  Airlines found: {len(airlines)}")
            for airline, count in sorted(airlines.items()):
                print(f"    - {airline}: {count} flights")
            
        else:
            print("❌ No flights found")
            print(f"📋 Diagnostics:")
            for diagnostic in scraper.diagnostics:
                print(f"  - {diagnostic}")
        
    except Exception as e:
        print(f"\n❌ Error during scraping: {str(e)}")
        print(f"📋 Diagnostics:")
        for diagnostic in scraper.diagnostics:
            print(f"  - {diagnostic}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    print("\nNote: This test requires Chrome/Chromium to be installed")
    print("Make sure all dependencies are installed: pip install -r requirements.txt\n")
    
    asyncio.run(test_playwright_scraper())
