"""
Diagnostic script to check if PlaywrightScraper can extract prices
This script will:
1. Load MakeMyTrip page
2. Check for flight cards
3. Test price extraction
4. Save debug info
"""

import asyncio
from playwright.async_api import async_playwright
from app.utils.logger import logger
import re
from pathlib import Path
from datetime import datetime

async def diagnose_makemytrip_extraction():
    """Diagnostic test for price extraction from MakeMyTrip"""
    
    print("\n" + "=" * 80)
    print("MAKEMYTRIP PRICE EXTRACTION DIAGNOSTIC")
    print("=" * 80)
    
    async with async_playwright() as p:
        # Launch browser
        browser = await p.chromium.launch(headless=False)
        
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/140.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1440, "height": 1000},
        )
        
        page = await context.new_page()
        
        try:
            # Navigate to MakeMyTrip
            url = "https://www.makemytrip.com/flight/search?itinerary=DEL-BOM-07/09/2026&tripType=O&paxType=A-1_C-0_I-0&intl=false&cabinClass=E"
            
            print(f"\n📍 Loading: {url}")
            print("-" * 80)
            
            await page.goto(url, timeout=120000, wait_until="domcontentloaded")
            print("✅ Page loaded (domcontentloaded)")
            
            await page.wait_for_timeout(5000)
            print("⏳ Waited 5 seconds for JavaScript rendering")
            
            # Close modal if present
            try:
                modal = page.locator("button[data-cy='closeModal']").first
                if await modal.is_visible(timeout=2000):
                    await modal.click()
                    print("✅ Closed modal popup")
                    await page.wait_for_timeout(1000)
            except:
                pass
            
            # Try to click search button
            print("\n📌 Attempting to trigger search...")
            try:
                search_btn = page.locator("a.widgetSearchBtn, button[type='submit']").first
                if await search_btn.is_visible(timeout=2000):
                    await search_btn.click()
                    print("✅ Clicked search button")
                    await page.wait_for_timeout(8000)
                else:
                    print("⚠️  Search button not visible")
            except Exception as e:
                print(f"⚠️  Could not click search: {e}")
            
            # Test CSS selectors
            print("\n📋 Testing CSS Selectors:")
            print("-" * 80)
            
            selectors = [
                "div.fli-list",
                "div.listingCard",
                "div[class*='flightCard']",
                "div[class*='flight-card']",
                "[data-testid*='flight']",
                "div[class*='listing']",
                "article[class*='flight']",
                "div[role='listitem']",
            ]
            
            found_selector = None
            for selector in selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    if elements:
                        print(f"✅ {selector}: Found {len(elements)} elements")
                        found_selector = selector
                    else:
                        print(f"❌ {selector}: No elements found")
                except Exception as e:
                    print(f"❌ {selector}: Error - {e}")
            
            # Try JavaScript detection
            print("\n🔍 JavaScript-based Detection:")
            print("-" * 80)
            
            flight_count_js = await page.evaluate(
                """
                () => {
                    const containers = document.querySelectorAll(
                        'div[class*="card"], div[class*="flight"], article, li[class*="item"], div[role="listitem"]'
                    );
                    
                    let count = 0;
                    const samples = [];
                    
                    for (const container of containers) {
                        const text = container.textContent;
                        const hasTime = /\\d{2}:\\d{2}/.test(text);
                        const hasPrice = /[₹£€$]|\\d{3,}/.test(text);
                        const hasAirline = /IndiGo|Air India|SpiceJet|Akasa|Vistara|Indigo/i.test(text);
                        
                        if (hasTime && hasPrice && hasAirline) {
                            count++;
                            if (samples.length < 2) {
                                samples.push({
                                    text: text.substring(0, 200),
                                    hasTime,
                                    hasPrice,
                                    hasAirline
                                });
                            }
                        }
                    }
                    
                    return { count, samples };
                }
                """
            )
            
            print(f"✅ JavaScript found {flight_count_js['count']} potential flights")
            if flight_count_js['samples']:
                for i, sample in enumerate(flight_count_js['samples']):
                    print(f"\n  Sample {i+1}:")
                    print(f"    Text: {sample['text'][:100]}...")
                    print(f"    Has Time: {sample['hasTime']}")
                    print(f"    Has Price: {sample['hasPrice']}")
                    print(f"    Has Airline: {sample['hasAirline']}")
            
            # Extract actual flight data if found
            if found_selector or flight_count_js['count'] > 0:
                print("\n💰 Testing Price Extraction:")
                print("-" * 80)
                
                selector_to_use = found_selector or 'div'
                flights = await page.query_selector_all(selector_to_use)
                
                prices_found = []
                for idx, flight in enumerate(flights[:5]):  # Check first 5
                    try:
                        text = await flight.inner_text()
                        
                        # Extract prices using regex
                        price_patterns = [
                            r"(?:₹|Rs\.?|INR)\s*([\d,]+)",
                            r"₹\s*([\d,]+)",
                            r"([\d,]+)\s*(?:₹|Rs\.?|INR)",
                            r"(?:Price|Cost)[:\s]*([\d,]+)",
                            r"([\d]{3,})",
                        ]
                        
                        price = None
                        for pattern in price_patterns:
                            match = re.search(pattern, text, re.IGNORECASE)
                            if match:
                                try:
                                    price_str = match.group(1).replace(",", "").strip()
                                    price_val = int(price_str)
                                    if price_val > 100:
                                        price = price_val
                                        break
                                except:
                                    continue
                        
                        if price:
                            prices_found.append(price)
                            print(f"✅ Flight {idx+1}: ₹{price:,} - {text[:80]}...")
                        else:
                            print(f"❌ Flight {idx+1}: No price found - {text[:80]}...")
                    
                    except Exception as e:
                        print(f"❌ Flight {idx+1}: Error extracting - {e}")
                
                if prices_found:
                    print(f"\n✅ Successfully extracted {len(prices_found)} prices!")
                    print(f"   Prices: {prices_found}")
                else:
                    print(f"\n❌ Could not extract any prices from {len(flights)} flights found")
            
            else:
                print("\n❌ No flight cards found with any selector!")
                print("\n📊 Page Analysis:")
                page_html = await page.content()
                print(f"   Page size: {len(page_html)} bytes")
                
                # Check for common error messages
                if "no flights" in page_html.lower():
                    print("   ⚠️  Page contains 'no flights' message")
                if "searching" in page_html.lower() or "loading" in page_html.lower():
                    print("   ⚠️  Page appears to be in loading state")
                if "verify" in page_html.lower() or "captcha" in page_html.lower():
                    print("   ⚠️  CAPTCHA or verification detected")
            
            # Save full page HTML for inspection
            debug_dir = Path(__file__).resolve().parents[2] / "outputs" / "debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            html_file = debug_dir / f"diagnostic_del_bom_{timestamp}.html"
            screenshot_file = debug_dir / f"diagnostic_del_bom_{timestamp}.png"
            
            await page.screenshot(path=str(screenshot_file), full_page=True)
            html_file.write_text(await page.content())
            
            print(f"\n📁 Debug files saved:")
            print(f"   HTML: {html_file.name}")
            print(f"   Screenshot: {screenshot_file.name}")
            
        except Exception as e:
            print(f"\n❌ Error during diagnosis: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            await page.close()
            await context.close()
            await browser.close()
    
    print("\n" + "=" * 80)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 80 + "\n")

if __name__ == "__main__":
    asyncio.run(diagnose_makemytrip_extraction())
