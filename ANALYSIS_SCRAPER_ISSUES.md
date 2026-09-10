# Flight-Fare-Dashboard Scraper Analysis
## Why Single Airline Scraper Fails vs Multi-Airline Success

**Date:** 2026-09-01  
**Status:** Root Cause Analysis Complete

---

## EXECUTIVE SUMMARY

The **single airline scraper (Ryanair) is NOT working** while the **multi-airline scraper IS working** because:

1. ❌ **Ryanair Scraper**: No data normalization, no database integration, inconsistent Excel export
2. ✅ **Multi-Airline Scraper**: Comprehensive data validation, database persistence, consistent export format
3. ⚠️ **PlaywrightScraper (MakeMyTrip)**: Different field names, no price validation, Excel schema issues

---

## ROOT CAUSE ANALYSIS

### 1. RYANAIR SCRAPER - NOT WORKING ❌

#### **Problem 1: Unsafe Price Handling** 
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py#L193-L230)

The `_extract_flights_from_api()` method returns flights with **mixed price types**:

```python
# Line 193-230: Multiple price extraction paths
price = None
regular_fare = flight.get("regularFare") or {}
fares = regular_fare.get("fares") or []
if fares:
    fare = fares[0].get("amount")  # Could be float, int, or string
if fare is None:
    fare = flight.get("price", {}).get("value")  # Different source
    
results.append({
    "price": fare if fare is not None else "N/A",  # ⚠️ Mixed types!
    ...
})
```

**Issue:**
- `price` can be: `float`, `int`, `str("N/A")`, or `None`
- No validation that `fare` is numeric
- API response structure varies between flights
- String "N/A" causes Excel export to fail

#### **Problem 2: _parse_flight_card Returns Invalid Data**
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py#L310-L340)

```python
# Line 310-340: Card parsing
price = "N/A"
text_price_match = re.search(r"(?:€|EUR)\s*([\d,.]+)", card_text or "", re.I)
if text_price_match:
    price = float(text_price_match.group(1).replace(",", ""))  # ✓ Good

# BUT if regex fails:
for selector in price_selectors:
    price_elem = await card.query_selector(selector)
    if price_elem:
        price_text = await price_elem.text_content()
        price_match = re.search(r"(?:€|EUR)?\s*([\d.]+)", price_text.replace(',', ''), re.I)
        if price_match:
            price = float(price_match.group(1))
            break

# ⚠️ If NO match: price stays as "N/A" string
flight_record = {
    ...
    "price": price,  # String "N/A" here!
    ...
}
```

**Issue:**
- Fallback selectors (lines 326-333) don't find prices on modern Ryanair site
- Returns `price: "N/A"` as string instead of numeric or None
- Later Excel export crashes on mixed string/float columns

#### **Problem 3: No Data Normalization**
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py#L1-50)

The RyanairScraper class:
- ✅ Extracts flights with multiple methods
- ❌ **Does NOT normalize data before returning**
- ❌ **Does NOT validate price is numeric**
- ❌ **Does NOT integrate with database**

Contrast with [multi-airline approach (line 463-467 in scraper_routes.py)](backend/app/routes/scraper_routes.py#L463-L467):

```python
# MULTI-AIRLINE: Data validation before database
price = _numeric_price(flight_data.get("price"))
if price is None:
    logger.debug("Skipping flight without numeric price: %s", flight_data)
    continue  # ✓ Only save valid prices!
```

#### **Problem 4: No Excel Export Integration**
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py) - **Missing!**

RyanairScraper:
- ❌ No `export_to_excel()` method
- ❌ No column structure defined
- ❌ No empty dataframe fallback

PlaywrightScraper has this (line 625-655):
```python
def export_to_excel(self, data: List[dict], filename: str) -> str:
    columns = [...]
    df = pd.DataFrame(data, columns=columns)  # ✓ Preserves columns when empty
```

But RyanairScraper doesn't implement this for single airline use.

#### **Problem 5: run_scraper() Not Adapted for Ryanair**
**File:** [backend/app/routes/scraper_routes.py](backend/app/routes/scraper_routes.py#L379-L430)

The `run_scraper()` function:
```python
async def run_scraper(task_id: str, request: ScrapeRequest):
    scraper = PlaywrightScraper(task_id=task_id)  # ⚠️ ALWAYS PlaywrightScraper!
    result = await scraper.scrape(...)
```

**Issue:**
- ✅ Works for PlaywrightScraper (MakeMyTrip)
- ❌ **RyanairScraper is NOT used here**
- ❌ No conditional logic to select scraper by airline
- The `/start-scrape` endpoint only works for MakeMyTrip!

---

### 2. MULTI-AIRLINE SCRAPER - WORKING ✅

#### **Why run_multi_airline_scraper() Succeeds**
**File:** [backend/app/routes/scraper_routes.py](backend/app/routes/scraper_routes.py#L433-L570)

#### **Success Factor 1: Price Validation**
**Lines 463-477:**
```python
# ✓ VALIDATION BEFORE DATABASE
for flight_data in flights:
    price = _numeric_price(flight_data.get("price"))
    if price is None:
        logger.debug("Skipping flight without numeric price: %s", flight_data)
        continue  # Only save valid prices

    flight = Flight(
        price=price,  # ✓ Guaranteed numeric
        ...
    )
    db.add(flight)
```

**Success Factor 2: Excel Row Normalization**
**Lines 442-455:**
```python
def _excel_flight_row(flight_data: dict, task_id: str, scrape_status: str = "scraped") -> dict:
    """Normalize any scraper output into an Excel-friendly row."""
    return {
        "task_id": task_id,
        "scrape_status": scrape_status,
        "airline": flight_data.get("airline"),  # Safe .get() with default None
        "price": flight_data.get("price"),
        # ... 16 more fields
    }
```

**Why this works:**
- Uses `.get()` with defaults (never crashes on missing keys)
- Coerces all scrapers to same output format
- Works even when flight_data is partial/broken

**Success Factor 3: Consistent Excel Export**
**Lines 35-44 & 71-76:**
```python
EXCEL_EXPORT_COLUMNS = [
    "task_id", "scrape_status", "airline", "origin", "destination", "date",
    "departure_time", "arrival_time", "duration", "price", "currency", "stops",
    "flight_number", "booking_url", "page_title", "flight_card_count",
    "debug_screenshot", "debug_html", "scraped_at",
]

def _export_multi_airline_excel(rows: list, request: MultiAirlineScrapeRequest, task_id: str):
    """Always write an Excel workbook, even when every scraper returned zero flights."""
    filename = f"{request.reportName}_{task_id}"
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    filepath = OUTPUTS_DIR / f"{filename}.xlsx"
    df = pd.DataFrame(rows, columns=EXCEL_EXPORT_COLUMNS)  # ✓ Column order guaranteed!
    df.to_excel(filepath, index=False)
    return filepath, f"{filename}.xlsx"
```

**Why this works:**
- ✅ DataFrame created with explicit column order
- ✅ Empty columns are NaN (valid in Excel)
- ✅ Never crashes on missing data
- ✅ Can export 0 flights (still valid workbook)

**Success Factor 4: Fallback for No Flights**
**Lines 520-524:**
```python
# If scraper returns 0 flights, still export debug records
if flights:
    excel_rows.extend([
        _excel_flight_row(flight_data, task_id)
        for flight_data in flights
    ])
else:
    debug_records = getattr(scraper, "debug_records", []) if scraper else []
    if debug_records:
        excel_rows.extend([
            _excel_flight_row(record, task_id, record.get("scrape_status", "no_flights_found"))
            for record in debug_records
        ])
    else:
        excel_rows.append(_empty_excel_row(request, task_id, airline, "no_flights_found"))
```

**Why this works:**
- ✅ Always produces Excel output
- ✅ Exports debug info when flights are empty
- ✅ Never leaves user with no output file

---

### 3. PLAYWRIGHTSCRAPER (MAKEMYTRIP) - HAS ISSUES ⚠️

#### **Problem 1: Inconsistent Field Names**
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py#L590-L610)

```python
# Line 590-610: Different field names than multi-airline!
records[record_key] = {
    "Origin": origin,              # ⚠️ Capitalized (should be lowercase "origin")
    "Destination": dest,           # ⚠️ Capitalized
    "Flight Date": flight_date,    # ⚠️ Spaces in names
    "Airline": airline,            # ⚠️ Capitalized
    "Airline Code": code,          # ⚠️ Spaces
    "Price": price,                # ⚠️ Capitalized
    "Departure Time": times.get("departure"),  # ⚠️ Spaces
    "Arrival Time": times.get("arrival"),      # ⚠️ Spaces
    "Scraped Date": datetime.today().strftime("%d/%m/%Y"),
    "Base Fare": int(price * 0.8),
    "Taxes": int(price * 0.12),
    "Surcharge": int(price * 0.08),
}
```

**Issue:**
- Uses **capitalized field names** with **spaces**
- Multi-airline uses **lowercase with underscores**
- These become **different columns** in Excel!
- Breaks data consistency across different scrapers
- Hard to process programmatically

#### **Problem 2: No Price Validation**
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py#L544-L558)

```python
# Line 544-558: No validation that price exists
def _extract_price(self, text: str) -> Optional[int]:
    """Extract price from flight text"""
    match = re.search(r"(?:₹|Rs\.?|INR)\s?([\d,]+)", text)
    if match:
        try:
            return int(match.group(1).replace(",", ""))
        except:
            return None
    return None
```

**Issue:**
- Returns `None` if regex fails
- When `None`, flight is **skipped** (line 570):
  ```python
  if not airline or not price:
      continue  #  No record of this flight attempt!
  ```
- No fallback or debug record
- Silent failures (user doesn't know scraping happened)

#### **Problem 3: Excel Export Has Empty DataFrame Risk**
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py#L625-L655)

```python
# Line 625-655: Export without handling empty data
def export_to_excel(self, data: List[dict], filename: str) -> str:
    columns = [...]
    df = pd.DataFrame(data, columns=columns)
    
    #  If data is empty list, DataFrame has NO ROWS
    # But columns are set, so it should work...
    
    # However, field names don't match multi-airline format!
```

**Issue:**
- Different column names than multi-airline format
- Can't be combined with other scrapers' exports
- Validation at line 652:
  ```python
  saved = pd.read_excel(filepath, sheet_name="Flights")
  if len(saved) != len(data):
      raise RuntimeError(...)
  ```
  This fails if Excel corrupts empty columns.

#### **Problem 4: No Database Integration**
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py)

- ❌ No database models used
- ❌ No price history tracking
- ❌ No task tracking in DB
- ❌ Excel-only storage (bad for analytics)

---

## DETAILED COMPARISON TABLE

| Aspect | Ryanair Scraper | Multi-Airline | PlaywrightScraper |
|--------|-----------------|----------------|--------------------|
| **Price Type** | Mixed (str/"N/A"/float) | ✅ Validated numeric | Mixed (int/None) |
| **Field Names** | lowercase_with_underscore | ✅ lowercase_with_underscore | ⚠️ Capitalized With Spaces |
| **Excel Export** | ❌ Not implemented | ✅ `_export_multi_airline_excel()` | ✓ But inconsistent schema |
| **Data Validation** | ❌ None | ✅ `_numeric_price()` | ⚠️ Partial (price only) |
| **Database** | ❌ None | ✅ ScrapingTask, Flight, PriceHistory | ❌ None |
| **Empty Data Handling** | ❌ Crashes | ✅ Creates empty row | ✓ Has columns defined |
| **Debug Records** | ✅ Saves on error | ✅ Exported to Excel | ✓ Saves diagnostics |
| **Route Integration** | ✅ Used in run_multi_airline_scraper | ✅ Primary | ✅ Used in run_scraper |
| **Error Recovery** | ⚠️ API + JS fallback | ✅ Try-catch + fallback rows | ✅ Try-catch + diagnostics |

---

## SPECIFIC CODE ISSUES TO FIX

### ISSUE #1: RyanairScraper Price Extraction
**Severity:** 🔴 CRITICAL  
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py#L326-L340)  
**Lines:** 326-340  
**Type:** Data type mismatch

**Current Code:**
```python
# Line 326-340
if price == "N/A":
    for selector in price_selectors:
        price_elem = await card.query_selector(selector)
        if price_elem:
            price_text = await price_elem.text_content()
            price_match = re.search(r"(?:€|EUR)?\s*([\d.]+)", price_text.replace(',', ''), re.I)
            if price_match:
                price = float(price_match.group(1))
                break

# ⚠️ If NO match found, price remains "N/A" string
flight_record = {
    "price": price,  # Could be string "N/A"!
}
```

**Fix Required:**
```python
# BEFORE returning flight_record, validate:
if isinstance(price, str) or price == "N/A":
    logger.warning(f"Skipping flight with invalid price: {price}")
    return None  # Don't return broken data

if not isinstance(price, (int, float)):
    logger.warning(f"Price is not numeric: {price}")
    return None
```

### ISSUE #2: API Response Price Extraction
**Severity:** 🔴 CRITICAL  
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py#L193-L210)  
**Lines:** 193-210  
**Type:** Unsafe type conversion

**Current Code:**
```python
# Line 193-210
fare = None
regular_fare = flight.get("regularFare") or {}
fares = regular_fare.get("fares") or []
if fares:
    fare = fares[0].get("amount")  # ⚠️ No validation!
if fare is None:
    fare = flight.get("price", {}).get("value")  # ⚠️ Nested dict, could fail!

# ...later:
results.append({
    "price": fare if fare is not None else "N/A",  # String fallback!
})
```

**Fix Required:**
```python
# Use helper function like multi-airline:
from app.routes.scraper_routes import _numeric_price

fare = None
regular_fare = flight.get("regularFare") or {}
fares = regular_fare.get("fares") or []
if fares:
    potential_price = fares[0].get("amount")
    fare = _numeric_price(potential_price)  # ✓ Safe conversion
    
if fare is None:
    potential_price = flight.get("price", {})
    if isinstance(potential_price, dict):
        potential_price = potential_price.get("value")
    fare = _numeric_price(potential_price)  # ✓ Safe conversion

# Only add if numeric
if fare is not None:
    results.append({...})
```

### ISSUE #3: No Excel Export Implementation
**Severity:** 🔴 CRITICAL  
**File:** [backend/app/scraper/ryanair_scraper.py](backend/app/scraper/ryanair_scraper.py)  
**Lines:** None (missing method)  
**Type:** Missing method

**Fix Required:**
Add to RyanairScraper class:
```python
def export_to_excel(self, data: List[dict], filename: str) -> str:
    """Export Ryanair flights to Excel with proper schema"""
    from app.routes.scraper_routes import EXCEL_EXPORT_COLUMNS, _excel_flight_row
    
    rows = [_excel_flight_row(flight, "manual") for flight in data]
    
    os.makedirs("outputs", exist_ok=True)
    filepath = f"outputs/{filename}.xlsx"
    
    df = pd.DataFrame(rows, columns=EXCEL_EXPORT_COLUMNS)
    df.to_excel(filepath, index=False)
    
    logger.info(f"Ryanair data exported to {filepath}")
    return filepath
```

### ISSUE #4: run_scraper() Doesn't Support Ryanair
**Severity:** 🔴 CRITICAL  
**File:** [backend/app/routes/scraper_routes.py](backend/app/routes/scraper_routes.py#L379-L430)  
**Lines:** 379-430  
**Type:** Missing airline selector logic

**Current Code:**
```python
async def run_scraper(task_id: str, request: ScrapeRequest):
    # ...
    scraper = PlaywrightScraper(task_id=task_id)  # ⚠️ ALWAYS Playwright!
    result = await scraper.scrape(...)
```

**Fix Required:**
```python
async def run_scraper(task_id: str, request: ScrapeRequest):
    """Execute scraper in background with airline selection"""
    try:
        logger.info(f"Executing scrape task {task_id}")
        
        # ✅ SELECT SCRAPER BY AIRLINE
        if request.airline == "Ryanair":
            scraper = RyanairScraper(task_id=task_id, debug_dir=DEBUG_DIR)
            routes = [{"origin": request.origin, "destination": request.destination}]
            result = await scraper.scrape(
                routes=routes,
                start_date=request.outboundDateFrom,
                end_date=request.outboundDateTo,
                num_passengers=request.passengerType.adult
            )
            filename = f"{request.reportName}_{task_id}"
            filepath = scraper.export_to_excel(result, filename)
        else:
            # ✅ Default to PlaywrightScraper (MakeMyTrip) for other airlines
            scraper = PlaywrightScraper(task_id=task_id)
            routes = [(request.origin, request.destination)]
            airlines = None if request.airline == "all" else [request.airline]
            travel_dates = _build_travel_dates(request)
            result = await scraper.scrape(routes=routes, airlines=airlines, dates=travel_dates)
            filename = f"{request.reportName}_{task_id}"
            filepath = scraper.export_to_excel(result, filename)
        
        # ...rest of the code
```

### ISSUE #5: PlaywrightScraper Field Names Inconsistency
**Severity:** 🟡 HIGH  
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py#L590-L610)  
**Lines:** 590-610  
**Type:** Schema mismatch

**Current Code:**
```python
records[record_key] = {
    "Origin": origin,  # ⚠️ Wrong format!
    "Destination": dest,
    "Flight Date": flight_date,
    # ... capitalized field names
}
```

**Fix Required:**
```python
records[record_key] = {
    "origin": origin,  # ✓ Match multi-airline format
    "destination": dest,
    "date": flight_date,
    "airline": airline,
    "departure_time": times.get("departure"),
    "arrival_time": times.get("arrival"),
    "price": price,
    "currency": "INR",  # ✓ Add currency
    "scraped_at": datetime.today().isoformat(),
    # ✅ Drop calculated fields (Base Fare, Taxes, Surcharge)
    # They should be calculated in analysis layer, not scraper
}
```

### ISSUE #6: PlaywrightScraper Excel Export Schema Mismatch
**Severity:** 🟡 HIGH  
**File:** [backend/app/scraper/playwright_scraper.py](backend/app/scraper/playwright_scraper.py#L625-L655)  
**Lines:** 625-655  
**Type:** Schema inconsistency

**Current Code:**
```python
def export_to_excel(self, data: List[dict], filename: str) -> str:
    columns = [
        "Origin", "Destination", "Flight Date", "Airline", "Airline Code",
        "Price", "Departure Time", "Arrival Time", "Scraped Date",
        "Base Fare", "Taxes", "Surcharge",
    ]
    df = pd.DataFrame(data, columns=columns)  # ⚠️ Wrong columns!
```

**Fix Required:**
```python
def export_to_excel(self, data: List[dict], filename: str) -> str:
    """Export with multi-airline compatible schema"""
    from app.routes.scraper_routes import EXCEL_EXPORT_COLUMNS, _excel_flight_row
    
    # ✓ Normalize to standard schema
    rows = []
    for flight in data:
        row = _excel_flight_row(
            {
                "airline": flight.get("Airline"),
                "origin": flight.get("Origin"),
                "destination": flight.get("Destination"),
                "date": flight.get("Flight Date"),
                "departure_time": flight.get("Departure Time"),
                "arrival_time": flight.get("Arrival Time"),
                "price": flight.get("Price"),
                "currency": "INR",
                "scraped_at": flight.get("Scraped Date"),
            },
            task_id="manual"
        )
        rows.append(row)
    
    os.makedirs("outputs", exist_ok=True)
    filepath = f"outputs/{filename}.xlsx"
    
    df = pd.DataFrame(rows, columns=EXCEL_EXPORT_COLUMNS)
    df.to_excel(filepath, index=False)
    
    logger.info(f"Playwright data exported to {filepath} with {len(rows)} rows")
    return filepath
```

---

## SUMMARY OF FIXES

| Issue | File | Lines | Fix Type | Impact |
|-------|------|-------|----------|--------|
| #1: Price string fallback | ryanair_scraper.py | 326-340 | Add validation | 🔴 CRITICAL |
| #2: API price unsafe conversion | ryanair_scraper.py | 193-210 | Use _numeric_price() | 🔴 CRITICAL |
| #3: No Excel export | ryanair_scraper.py | (missing) | Add method | 🔴 CRITICAL |
| #4: No airline selector | scraper_routes.py | 379-430 | Add if/else logic | 🔴 CRITICAL |
| #5: Field name mismatch | playwright_scraper.py | 590-610 | Rename fields | 🟡 HIGH |
| #6: Excel schema mismatch | playwright_scraper.py | 625-655 | Use standard schema | 🟡 HIGH |

---

## EXECUTION PRIORITY

1. **Immediately fix:** Issues #1, #2, #3, #4 (CRITICAL - data quality)
2. **Then fix:** Issues #5, #6 (HIGH - consistency)
3. **Finally:** Database integration for RyanairScraper

---

## TESTING STRATEGY

After fixes, test with:

```bash
# Test Ryanair with multi-airline endpoint
curl -X POST http://localhost:8000/api/start-multi-airline-scrape \
  -H "Content-Type: application/json" \
  -d '{
    "reportName": "Ryanair Test",
    "airline": "Ryanair",
    "origin": "DUB",
    "destination": "STN",
    "startDate": "2026-06-15",
    "numPassengers": 1,
    "includeCompetitors": false
  }'

# Check task status
curl http://localhost:8000/api/scraping-status/{task_id}

# Verify Excel export has proper schema
# Check outputs/ directory for xlsx file
```

---

## ROOT CAUSE CONCLUSION

**Why Ryanair scraper is broken:**
1. Price extraction returns strings ("N/A") instead of numeric values ❌
2. No data validation before returning flights ❌
3. No export_to_excel() implementation ❌
4. Not used in run_scraper() endpoint ❌

**Why multi-airline scraper works:**
1. Uses _numeric_price() for validation ✅
2. Uses _excel_flight_row() for normalization ✅
3. _export_multi_airline_excel() handles empty data ✅
4. Database integration filters bad data ✅

**Why PlaywrightScraper has issues:**
1. Uses wrong field names (capitalized with spaces) ⚠️
2. No price validation (silently skips missing prices) ⚠️
3. Export schema different from multi-airline ⚠️
4. No database integration ⚠️

The multi-airline scraper succeeds because it treats all scrapers as unreliable data sources and validates everything before storing/exporting.
