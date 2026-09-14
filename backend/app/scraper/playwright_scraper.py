from playwright.async_api import async_playwright
import asyncio
import pandas as pd
from datetime import datetime, timedelta
import re
from typing import Iterable, List, Optional, Tuple
import json
import os
from pathlib import Path
from app.utils.logger import logger

MIN_VALID_FARE_INR = 1000.0

class PlaywrightScraper:
    def __init__(self, task_id: Optional[str] = None):
        self.task_id = task_id or "manual"
        self.diagnostics: List[str] = []
        self.debug_dir = Path(__file__).resolve().parents[2] / "outputs" / "debug"
        self.airlines = [
            "Air India Express", "IndiGo", "Air India", "SpiceJet", "Akasa Air",
            "Vistara", "Alliance Air", "Star Air", "Fly91",
        ]
        self.airline_codes = {
            "IndiGo": "6E",
            "Air India": "AI",
            "SpiceJet": "SG",
            "Air India Express": "IX",
            "Akasa Air": "QP",
            "Vistara": "UK",
            "Alliance Air": "9I",
            "Star Air": "S5",
            "Fly91": "IC",
        }
        self.base_url = "https://www.makemytrip.com/flight/search"
        self.airport_codes = {
            "DELHI": "DEL",
            "NEW DELHI": "DEL",
            "DEL": "DEL",
            "MUMBAI": "BOM",
            "BOMBAY": "BOM",
            "BOM": "BOM",
            "BENGALURU": "BLR",
            "BANGALORE": "BLR",
            "BLR": "BLR",
            "CHENNAI": "MAA",
            "MAA": "MAA",
            "KOLKATA": "CCU",
            "CALCUTTA": "CCU",
            "CCU": "CCU",
            "HYDERABAD": "HYD",
            "HYD": "HYD",
            "PUNE": "PNQ",
            "PNQ": "PNQ",
            "GOA": "GOI",
            "GOI": "GOI",
            "AHMEDABAD": "AMD",
            "AMD": "AMD",
        }

    async def scrape(
        self,
        routes: List[Tuple[str, str]],
        airlines: Optional[List[str]] = None,
        days: int = 30,
        dates: Optional[Iterable[datetime]] = None,
    ) -> List[dict]:
        """
        Scrape flight prices from MakeMyTrip
        
        Args:
            routes: List of (origin, destination) tuples
            airlines: Specific airlines to scrape (None = all)
            days: Number of days to scrape when dates are not provided
            dates: Exact travel dates to scrape
            
        Returns:
            List of flight records
        """
        all_data = []
        normalized_routes = self._normalize_routes(routes)
        flights_to_scrape = self._prepare_flights(normalized_routes, days=days, dates=dates)
        
        async with async_playwright() as p:
            launch_options = {
                "headless": False,
                "slow_mo": 500,
            }
            chrome_path = "C:/Program Files/Google/Chrome/Application/chrome.exe"
            if os.path.exists(chrome_path):
                launch_options["executable_path"] = chrome_path

            browser = await p.chromium.launch(**launch_options)
            # MakeMyTrip's flight API often stays on its loading screen for a
            # bare Playwright context.  Use a normal India-based Chrome
            # browser profile and remove automation-only browser signals.
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/140.0.0.0 Safari/537.36"
                ),
                locale="en-IN",
                timezone_id="Asia/Kolkata",
                viewport={"width": 1440, "height": 1000},
                extra_http_headers={
                    "Accept-Language": "en-IN,en;q=0.9",
                    "Upgrade-Insecure-Requests": "1",
                },
            )
            await context.add_init_script(
                """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-IN', 'en']});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                window.chrome = window.chrome || { runtime: {} };
                """
            )
            
            # MMT is sensitive to many parallel tabs and often never reaches networkidle.
            batch_size = 2
            for i in range(0, len(flights_to_scrape), batch_size):
                batch = flights_to_scrape[i:i+batch_size]
                logger.info(f"Processing batch {i//batch_size + 1} of {(len(flights_to_scrape)-1)//batch_size + 1}")
                
                tasks = [
                    self._scrape_route(
                        await context.new_page(),
                        flight['origin'],
                        flight['destination'],
                        flight['date'],
                        all_data,
                        airlines
                    )
                    for flight in batch
                ]
                
                await asyncio.gather(*tasks, return_exceptions=True)
            
            await context.close()
            await browser.close()
        
        return all_data

    def _normalize_routes(self, routes: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
        """Convert city names from the UI into MMT airport codes."""
        normalized = []
        for origin, destination in routes:
            origin_code = self._normalize_airport(origin)
            destination_code = self._normalize_airport(destination)
            if not origin_code or not destination_code:
                logger.error(
                    f"Invalid route values: origin={origin!r}, destination={destination!r}"
                )
                continue
            normalized.append((origin_code, destination_code))
        return normalized

    def _normalize_airport(self, value: str) -> Optional[str]:
        if not value:
            return None
        cleaned = value.strip().upper()
        return self.airport_codes.get(cleaned, cleaned if len(cleaned) == 3 else None)

    def _prepare_flights(
        self,
        routes: List[Tuple[str, str]],
        days: int,
        dates: Optional[Iterable[datetime]] = None,
    ) -> List[dict]:
        """Prepare flight search list"""
        flights = []
        travel_dates = list(dates or [])
        if not travel_dates:
            today = datetime.today()
            travel_dates = [today + timedelta(days=day_offset) for day_offset in range(days)]
        
        for origin, destination in routes:
            for travel_date in travel_dates:
                flight_date = travel_date.strftime("%d/%m/%Y")
                flights.append({
                    'origin': origin,
                    'destination': destination,
                    'date': flight_date
                })
        
        return flights

    async def _scrape_route(
        self,
        page,
        origin: str,
        dest: str,
        flight_date: str,
        all_data: list,
        airlines: Optional[List[str]] = None,
    ):
        """Scrape a single route"""
        try:
            url = f"{self.base_url}?itinerary={origin}-{dest}-{flight_date}&tripType=O&paxType=A-1_C-0_I-0&intl=false&cabinClass=E"
            
            logger.info(f"Loading {origin}-{dest} {flight_date}")
            
            # Navigate with longer timeout for slow MakeMyTrip
            try:
                await page.goto(url, timeout=120000, wait_until="domcontentloaded")
                logger.debug(f"Page loaded for {origin}-{dest} {flight_date}")
            except Exception as e:
                logger.warning(f"Page load timeout or error for {origin}-{dest}: {e}")
                # Continue anyway, sometimes content loads after timeout
                pass
            
            await page.wait_for_timeout(5000)
            
            # Close popup if present
            try:
                close_button = page.locator("button[data-cy='closeModal']").first
                if await close_button.is_visible(timeout=2000):
                    await close_button.click()
                    logger.debug(f"Closed modal for {origin}-{dest}")
                    await page.wait_for_timeout(1000)
            except Exception as e:
                logger.debug(f"No modal to close: {e}")

            # Force the page to execute the real search instead of sitting on the
            # static pre-results state that MakeMyTrip shows before the flight list is ready.
            search_attempts = 0
            max_search_attempts = 6
            search_done = False

            while search_attempts < max_search_attempts and not search_done:
                search_attempts += 1
                try:
                    selectors = [
                        'button:has-text("SEARCH")',
                        "button[type='submit']",
                        "a.widgetSearchBtn",
                        "div[role='button'][class*='search']",
                        ".searchBtn",
                        'button:has-text("Search")',
                        ".fswRevampedSearchButton",
                    ]
                    clicked = False
                    for selector in selectors:
                        try:
                            el = page.locator(selector).first
                            if await el.is_visible(timeout=1500):
                                await page.evaluate(
                                    """
                                    (selector) => {
                                        const node = document.querySelector(selector);
                                        if (node) {
                                            node.removeAttribute('disabled');
                                            node.classList.remove('disableBlock');
                                            node.style.pointerEvents = 'auto';
                                            node.style.opacity = '1';
                                            node.style.cursor = 'pointer';
                                        }
                                    }
                                    """,
                                    selector,
                                )
                                await el.click(timeout=10000)
                                logger.info("Triggered MMT Search for %s-%s %s (attempt %d)", origin, dest, flight_date, search_attempts)
                                clicked = True
                                break
                        except Exception:
                            continue

                    if clicked:
                        await page.wait_for_timeout(8000)
                        search_done = True
                        break

                    await page.wait_for_timeout(2000)
                except Exception as e:
                    logger.debug(f"Search button attempt {search_attempts} failed: {e}")
                    await page.wait_for_timeout(2000)

            if not search_done:
                logger.warning(f"Search trigger for {origin}-{dest} {flight_date} was not visible; continuing with page state check.")

            # Additional wait for content to render
            await page.wait_for_timeout(8000)

            # Try multiple strategies to find flights on MakeMyTrip
            selectors = await self._detect_flight_card_selector(page, origin, dest, flight_date)
            
            if not selectors:
                logger.error(f"No flight card selectors matched for {origin}-{dest} {flight_date}")
                await self._capture_diagnostic(page, origin, dest, flight_date, "flight_cards_not_loaded")
                
                # Log page content for debugging
                try:
                    page_content = await page.content()
                    logger.debug(f"Page HTML length: {len(page_content)}")
                    # Check for error messages
                    if "no flights" in page_content.lower() or "sorry" in page_content.lower():
                        logger.info(f"MakeMyTrip shows no flights available for {origin}-{dest} {flight_date}")
                except Exception as e:
                    logger.debug(f"Could not capture page content: {e}")
                
                return

            records = {}
            stable_rounds = 0
            last_record_count = 0
            result_wait_rounds = 0

            for scroll_round in range(80):
                card_count = await self._collect_visible_flights(
                    page=page,
                    selectors=selectors,
                    records=records,
                    origin=origin,
                    dest=dest,
                    flight_date=flight_date,
                    airlines=airlines,
                )

                if len(records) > 0:
                    result_wait_rounds += 1
                else:
                    result_wait_rounds = 0

                scroll_state = await self._scroll_results_page(page)
                await page.wait_for_timeout(1200)

                if len(records) == last_record_count:
                    stable_rounds += 1
                else:
                    stable_rounds = 0
                    last_record_count = len(records)

                logger.info(
                    "Scroll %s for %s-%s %s: visible_cards=%s unique_records=%s bottom=%s",
                    scroll_round + 1,
                    origin,
                    dest,
                    flight_date,
                    card_count,
                    len(records),
                    scroll_state.get("at_bottom"),
                )

                if len(records) > 0 and scroll_state.get("at_bottom") and stable_rounds >= 3:
                    break

                if len(records) == 0 and scroll_round >= 15:
                    logger.warning(f"No records after repeated waits for {origin}-{dest} {flight_date}; checking for result-state page again.")
                    await self._capture_diagnostic(page, origin, dest, flight_date, "flight_cards_not_loaded")
                    break

            # Final pass catches cards revealed by the last scroll.
            await self._collect_visible_flights(
                page=page,
                selectors=selectors,
                records=records,
                origin=origin,
                dest=dest,
                flight_date=flight_date,
                airlines=airlines,
            )

            all_data.extend(records.values())
            if not records:
                await self._capture_diagnostic(page, origin, dest, flight_date, "no_flight_records_extracted")
            logger.info(
                "Captured %s unique flights for %s-%s %s",
                len(records),
                origin,
                dest,
                flight_date,
            )
            
            await page.close()
            
        except Exception as e:
            logger.error(f"Error scraping {origin}-{dest}: {str(e)}")
            try:
                await self._capture_diagnostic(page, origin, dest, flight_date, "scrape_error")
            except Exception:
                pass
        finally:
            if not page.is_closed():
                await page.close()

    async def _capture_diagnostic(self, page, origin: str, dest: str, flight_date: str, reason: str):
        """Save the rendered page whenever flight records cannot be obtained."""
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        safe_date = flight_date.replace("/", "-")
        stem = f"{self.task_id}_{origin}_{dest}_{safe_date}_{reason}"
        screenshot = self.debug_dir / f"{stem}.png"
        html = self.debug_dir / f"{stem}.html"
        try:
            await page.screenshot(path=str(screenshot), full_page=True)
            html.write_text(await page.content(), encoding="utf-8")
            message = f"{origin}-{dest} {flight_date}: {reason}; diagnostics saved as {screenshot.name}"
        except Exception as exc:
            message = f"{origin}-{dest} {flight_date}: {reason}; could not save diagnostics ({exc})"
        self.diagnostics.append(message)
        logger.warning(message)

    async def _collect_visible_flights(
        self,
        page,
        selectors: str,
        records: dict,
        origin: str,
        dest: str,
        flight_date: str,
        airlines: Optional[List[str]] = None,
    ) -> int:
        """Collect currently rendered flight cards into records."""
        selector_parts = [part.strip() for part in (selectors or "").split(",") if part.strip()]
        flights = []
        seen = set()

        for selector in selector_parts:
            try:
                for element in await page.query_selector_all(selector):
                    element_key = str(id(element))
                    if element_key in seen:
                        continue
                    seen.add(element_key)
                    flights.append(element)
            except Exception as exc:
                logger.debug(f"Selector query failed for {selector}: {exc}")

        logger.debug(f"Found {len(flights)} flight cards on page for {origin}-{dest}")

        filtered_count = 0
        added_count = 0

        if len(flights) == 0:
            logger.info(f"CSS selector found no flights, trying JavaScript extraction for {origin}-{dest}")
            extracted = await self._extract_flights_via_javascript(page, origin, dest, flight_date, records, airlines)
            if extracted:
                return extracted

        for idx, flight in enumerate(flights):
            try:
                text = await flight.inner_text()
                text = re.sub(r"\s+", " ", text or "").strip()
                if not text or len(text) < 10:
                    filtered_count += 1
                    continue

                airline = self._extract_airline(text)
                times = self._extract_times(text)
                flight_number = self._extract_flight_number(text)
                price = self._extract_price(text)
                if price and flight_number:
                    flight_digits = re.search(r"(\d{3,5})$", flight_number)
                    if flight_digits and price == int(flight_digits.group(1)):
                        price = None
                duration = self._extract_duration(text)
                stops = self._extract_stops(text)

                if not airline or not price:
                    if not airline:
                        logger.debug(f"Flight {idx}: Skipped - no airline found in: {text[:80]}")
                    if not price:
                        logger.debug(f"Flight {idx}: Skipped - no price found in: {text[:80]}")
                    filtered_count += 1
                    continue

                code = self.airline_codes.get(airline)
                if airlines and airline not in airlines and code not in airlines:
                    logger.debug(f"Flight {idx}: Skipped - airline {airline} not in requested list {airlines}")
                    filtered_count += 1
                    continue

                record_key = (
                    origin,
                    dest,
                    flight_date,
                    code or airline,
                    flight_number or "",
                    times.get("departure"),
                    times.get("arrival"),
                    price,
                )
                if record_key in records:
                    filtered_count += 1
                    continue

                records[record_key] = {
                    "airline": airline,
                    "origin": origin,
                    "destination": dest,
                    "date": flight_date,
                    "flight_number": flight_number,
                    "departure_time": times.get("departure"),
                    "arrival_time": times.get("arrival"),
                    "duration": duration,
                    "price": price,
                    "currency": "INR",
                    "stops": stops,
                    "booking_url": page.url,
                    "scraped_at": datetime.today().isoformat(),
                }
                added_count += 1
                logger.debug(f"Flight {idx}: Added - {airline} {times.get('departure')}-{times.get('arrival')} ₹{price}")

            except Exception as e:
                logger.debug(f"Error parsing flight {idx}: {str(e)}")
                filtered_count += 1
                continue

        if len(flights) > 0:
            logger.info(f"Scroll results: {len(flights)} cards, {added_count} added to records, {filtered_count} filtered")

        return len(flights)

    async def _scroll_results_page(self, page) -> dict:
        """Scroll the main document and the largest scrollable listing container."""
        return await page.evaluate(
            """
            () => {
              const doc = document.scrollingElement || document.documentElement;
              const card = document.querySelector('div.fli-list, div.listingCard');
              let cardScroller = null;
              let node = card ? card.parentElement : null;
              while (node && node !== document.body) {
                const style = window.getComputedStyle(node);
                const canScroll = /(auto|scroll|overlay)/.test(style.overflowY) || node.scrollHeight > node.clientHeight + 40;
                if (canScroll && node.scrollHeight > node.clientHeight + 40) {
                  cardScroller = node;
                  break;
                }
                node = node.parentElement;
              }
              const elements = [doc, ...Array.from(document.querySelectorAll('main, section, div'))];
              const largestScroller = elements
                .filter(el => el && el.scrollHeight > el.clientHeight + 40)
                .sort((a, b) => (b.scrollHeight - b.clientHeight) - (a.scrollHeight - a.clientHeight))[0];
              const target = cardScroller || largestScroller || doc;
              const step = Math.max(window.innerHeight * 0.85, target.clientHeight * 0.85, 700);

              target.scrollTop = Math.min(target.scrollTop + step, target.scrollHeight);
              window.scrollBy(0, step);

              const docBottom = Math.ceil(window.scrollY + window.innerHeight) >= doc.scrollHeight - 8;
              const targetBottom = Math.ceil(target.scrollTop + target.clientHeight) >= target.scrollHeight - 8;

              return {
                scroll_top: target.scrollTop,
                scroll_height: target.scrollHeight,
                client_height: target.clientHeight,
                window_y: window.scrollY,
                document_height: doc.scrollHeight,
                at_bottom: docBottom || targetBottom
              };
            }
            """
        )

    def _extract_airline(self, text: str) -> Optional[str]:
        """Extract airline name from flight text - case insensitive"""
        if not text:
            return None
        
        text_lower = text.lower()
        
        # Exact matches first
        for airline in self.airlines:
            if airline.lower() in text_lower:
                return airline
        
        # Airline codes are usually present in the flight number even when
        # the card does not render the carrier name as text.
        abbrev_map = {
            "6e": "IndiGo",
            "ix": "Air India Express",
            "ai": "Air India",
            "sg": "SpiceJet",
            "qp": "Akasa Air",
            "uk": "Vistara",
            "9i": "Alliance Air",
            "s5": "Star Air",
            "ic": "Fly91",
        }
        
        for abbrev, airline in abbrev_map.items():
            if re.search(rf"(?<![a-z0-9]){re.escape(abbrev)}(?=\s*[-/]?\s*\d{{3,5}}|\b)", text_lower):
                return airline
        
        logger.debug(f"Could not extract airline from text: {text[:100]}")
        return None

    def _extract_price(self, text: str) -> Optional[float]:
        """Extract price from flight text - handles multiple formats"""
        if not text:
            return None
        
        try:
            price_text = re.sub(
                r"(?<![A-Z0-9])(?:[A-Z]{2}|[A-Z][0-9]|[0-9][A-Z])\s*[-/]?\s*\d{3,5}(?!\d)",
                " ",
                text,
                flags=re.IGNORECASE,
            )
            # A flight card can contain both the fare and a smaller "Lock this
            # price" amount. Prefer the largest explicit currency value.
            currency_patterns = [
                r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)",  # Indian rupee formats
                r"([\d,]+(?:\.\d+)?)\s*(?:₹|Rs\.?|INR)",  # Price before currency
            ]
            currency_values = []
            for pattern in currency_patterns:
                for match in re.finditer(pattern, price_text, re.IGNORECASE):
                    try:
                        currency_values.append(float(match.group(1).replace(",", "").strip()))
                    except (ValueError, IndexError):
                        continue

            valid_currency_values = [
                value for value in currency_values
                if value >= MIN_VALID_FARE_INR
            ]
            if valid_currency_values:
                return max(valid_currency_values)

            # Fall back to labelled fare values when the source omits a
            # currency symbol.
            labelled_patterns = [
                r"(?:Price|Cost)[:\s]*([\d,]+(?:\.\d+)?)", # Price label
                r"(?:Total|Amount)[:\s]*([\d,]+(?:\.\d+)?)",  # Amount label
            ]
            for pattern in labelled_patterns:
                match = re.search(pattern, price_text, re.IGNORECASE)
                if match:
                    try:
                        price_str = match.group(1).replace(",", "").strip()
                        price = float(price_str)
                        if price >= MIN_VALID_FARE_INR:
                            return price
                    except (ValueError, IndexError):
                        continue

            # Do not infer a fare from arbitrary numbers such as flight IDs,
            # durations, dates, or passenger counts.
            return None
        except Exception as e:
            logger.debug(f"Error extracting price from text: {e}")
            return None

    def _extract_times(self, text: str) -> dict:
        """Extract departure and arrival times"""
        times = re.findall(r"\d{2}:\d{2}", text)
        return {
            'departure': times[0] if len(times) > 0 else None,
            'arrival': times[1] if len(times) > 1 else None,
        }

    def _extract_flight_number(self, text: str) -> Optional[str]:
        """Extract flight number such as SG-9091 or 6E 204."""
        if not text:
            return None
        patterns = [
            r"(?:[A-Z]{2}|[A-Z][0-9]|[0-9][A-Z])[ -]?[0-9]{3,5}",
            r"(?:Air India|IndiGo|SpiceJet|Akasa|Vistara)[A-Za-z\s-]*([A-Z]{2,3}[ -]?\d{3,5})",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                candidate = match.group(0).strip()
                if re.search(r"\d", candidate):
                    return candidate.upper().replace(" ", "-")
        return None

    def _extract_duration(self, text: str) -> Optional[str]:
        """Extract a human-readable duration like 02h 20m."""
        if not text:
            return None
        match = re.search(r"(\d+h\s*\d+m|\d+\s*h\s*\d+\s*m|\d+h|\d+\s*h)", text, re.IGNORECASE)
        if match:
            return match.group(1).replace(" ", "").lower()
        return None

    def _extract_stops(self, text: str) -> Optional[str]:
        """Extract stop count language from the fare card."""
        if not text:
            return None
        text_lower = text.lower()
        if "non stop" in text_lower or "non-stop" in text_lower:
            return "Non stop"
        if "1 stop" in text_lower or "1-stop" in text_lower:
            return "1 stop"
        if "2 stop" in text_lower or "2-stop" in text_lower:
            return "2 stops"
        if "stop" in text_lower:
            return "Stop(s)"
        return "Non stop"

    async def _detect_flight_card_selector(self, page, origin: str, dest: str, flight_date: str) -> Optional[str]:
        """Detect the correct flight-card selector across older and newer MakeMyTrip DOMs."""
        selectors_list = [
            "div.fli-list",
            "div.listingCard",
            "div[class*='flightCard']",
            "div[class*='flight-card']",
            "div[class*='fli-card']",
            "div[class*='card']",
            "[data-testid*='flight']",
            "div[class*='listing']",
            "article[class*='flight']",
            "div[role='listitem']",
            "button[class*='flight']",
            "[class*='fare']",
        ]

        detected = []
        for selector in selectors_list:
            try:
                elements = await page.query_selector_all(selector)
                if elements:
                    detected.append(selector)
                    logger.info(f"Detected flight cards using selector: {selector}")
            except Exception as e:
                logger.debug(f"Selector check failed {selector}: {e}")

        if detected:
            return ", ".join(detected)

        try:
            selector = await self._detect_via_javascript(page)
            if selector:
                logger.info(f"Detected flight cards via JavaScript: {selector}")
                return selector
        except Exception as e:
            logger.debug(f"JavaScript detection failed: {e}")

        return None

    async def _detect_via_javascript(self, page) -> Optional[str]:
        """Use JavaScript to detect flight card elements"""
        try:
            result = await page.evaluate(
                """
                () => {
                    // Try to find flight-like elements using various strategies
                    const strategies = [
                        // Look for elements with price patterns
                        () => {
                            const els = document.querySelectorAll('[class*="price"], [class*="fare"]');
                            const candidates = [...els].filter(el => {
                                const text = el.textContent;
                                return /[₹£€$]|\\d{3,}/.test(text);
                            });
                            return candidates.length > 0 ? 'price-based' : null;
                        },
                        // Look for time patterns
                        () => {
                            const els = document.querySelectorAll('[class*="time"], [class*="departure"], [class*="arrival"]');
                            return els.length > 0 ? 'time-based' : null;
                        },
                        // Look for airline mentions
                        () => {
                            const els = document.querySelectorAll('[class*="airline"], [class*="carrier"], [class*="operator"]');
                            return els.length > 0 ? 'airline-based' : null;
                        },
                        // Look for generic card patterns
                        () => {
                            const cards = document.querySelectorAll('div[class*="card"], article, li[class*="item"]');
                            // Filter for cards with reasonable content length
                            const candidates = [...cards].filter(c => c.textContent.length > 50);
                            return candidates.length > 5 ? 'generic-card' : null;
                        }
                    ];
                    
                    for (const strategy of strategies) {
                        const result = strategy();
                        if (result) return result;
                    }
                    
                    return null;
                }
                """
            )
            return result
        except Exception as e:
            logger.debug(f"JavaScript evaluation failed: {e}")
            return None

    async def _extract_flights_via_javascript(self, page, origin: str, dest: str, flight_date: str, records: dict, airlines: Optional[List[str]] = None) -> int:
        """Extract flights using JavaScript when CSS selectors fail"""
        try:
            flights_data = await page.evaluate(
                """
                () => {
                    const flights = [];
                    
                    // Strategy 1: Look for common flight card containers
                    const containers = document.querySelectorAll(
                        'div[class*="card"], div[class*="flight"], article, li[class*="item"], ' +
                        'div[role="listitem"], [data-testid*="flight"]'
                    );
                    
                    for (const container of containers) {
                        const text = container.textContent;
                        
                        // Must contain time pattern (HH:MM) and price pattern
                        const hasTime = /\\d{2}:\\d{2}/.test(text);
                        const hasPrice = /[₹£€$]|\\d{3,}/.test(text);
                        const hasAirline = /IndiGo|Air India|SpiceJet|Akasa|Vistara|Alliance Air|Star Air|Fly91/i.test(text);
                        
                        if (hasTime && hasPrice && hasAirline) {
                            flights.push({
                                text: text.trim(),
                                html: container.outerHTML
                            });
                        }
                    }
                    
                    return flights;
                }
                """
            )
            
            logger.info(f"JavaScript extraction found {len(flights_data)} potential flights for {origin}-{dest}")
            
            added = 0
            for flight_data in flights_data:
                text = flight_data.get("text", "")
                
                try:
                    airline = self._extract_airline(text)
                    times = self._extract_times(text)
                    flight_number = self._extract_flight_number(text)
                    price = self._extract_price(text)
                    if price and flight_number:
                        flight_digits = re.search(r"(\d{3,5})$", flight_number)
                        if flight_digits and price == int(flight_digits.group(1)):
                            price = None
                    duration = self._extract_duration(text)
                    stops = self._extract_stops(text)

                    if not airline or not price:
                        logger.debug(f"Skipping flight - missing airline or price: {text[:60]}")
                        continue

                    code = self.airline_codes.get(airline)
                    if airlines and airline not in airlines and code not in airlines:
                        continue

                    record_key = (
                        origin,
                        dest,
                        flight_date,
                        code or airline,
                        flight_number or "",
                        times.get("departure"),
                        times.get("arrival"),
                        price,
                    )

                    if record_key not in records:
                        records[record_key] = {
                            "airline": airline,
                            "origin": origin,
                            "destination": dest,
                            "date": flight_date,
                            "flight_number": flight_number,
                            "departure_time": times.get("departure"),
                            "arrival_time": times.get("arrival"),
                            "duration": duration,
                            "price": price,
                            "currency": "INR",
                            "stops": stops,
                            "booking_url": page.url,
                            "scraped_at": datetime.today().isoformat(),
                        }
                        added += 1
                        logger.debug(f"Added via JS: {airline} {times.get('departure')}-{times.get('arrival')} ₹{price}")
                
                except Exception as e:
                    logger.debug(f"Error processing JS flight: {e}")
                    continue
            
            logger.info(f"JavaScript extraction added {added} flights to records")
            return added
        
        except Exception as e:
            logger.error(f"JavaScript flight extraction failed: {e}")
            return 0

    def export_to_excel(self, data: List[dict], filename: str) -> str:
        """Export data to Excel file"""
        try:
            # Preserve the expected spreadsheet headers even when the scraper
            # returns no flights.  An empty dataframe without columns creates
            # a workbook that cannot be meaningfully synced or visualized.
            # Define consistent columns from multi-airline schema
            columns = [
                "task_id", "scrape_status", "airline", "origin", "destination", "date",
                "departure_time", "arrival_time", "duration", "price", "currency", "stops",
                "flight_number", "booking_url", "page_title", "flight_card_count",
                "debug_screenshot", "debug_html", "scraped_at",
            ]
            
            # Normalize data rows to match schema
            rows = []
            for flight_data in data:
                row = {
                    "task_id": self.task_id,
                    "scrape_status": "scraped",
                    "airline": flight_data.get("airline"),
                    "origin": flight_data.get("origin"),
                    "destination": flight_data.get("destination"),
                    "date": flight_data.get("date"),
                    "departure_time": flight_data.get("departure_time"),
                    "arrival_time": flight_data.get("arrival_time"),
                    "duration": flight_data.get("duration"),
                    "price": flight_data.get("price"),
                    "currency": flight_data.get("currency", "INR"),
                    "stops": flight_data.get("stops"),
                    "flight_number": flight_data.get("flight_number"),
                    "booking_url": flight_data.get("booking_url"),
                    "page_title": flight_data.get("page_title"),
                    "flight_card_count": flight_data.get("flight_card_count"),
                    "debug_screenshot": flight_data.get("debug_screenshot"),
                    "debug_html": flight_data.get("debug_html"),
                    "scraped_at": flight_data.get("scraped_at") or datetime.today().isoformat(),
                }
                rows.append(row)
            
            df = pd.DataFrame(rows, columns=columns)
            
            # Create output directory
            os.makedirs("outputs", exist_ok=True)
            
            filepath = f"outputs/{filename}.xlsx"
            
            with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name="Flights", index=False)

            # Verify the generated workbook contains every scraped record.
            saved = pd.read_excel(filepath, sheet_name="Flights")
            if len(saved) != len(data):
                raise RuntimeError(
                    f"Excel validation failed: wrote {len(data)} scraped rows but read back {len(saved)} rows"
                )
            
            logger.info(f"Data exported to {filepath}")
            return filepath
            
        except Exception as e:
            logger.error(f"Error exporting to Excel: {str(e)}")
            raise
