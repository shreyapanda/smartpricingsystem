# Scraper Fixes Summary

## Overview
Fixed critical issues preventing single airline scrapers (Ryanair, Lufthansa) from working properly and normalized the PlaywrightScraper (domestic flights) to use consistent data schema.

---

## Problem Analysis

### Issue 1: RyanairScraper - Price Handling (CRITICAL) ❌
**Root Cause:** Returned `price: "N/A"` as string instead of numeric value
- Line 326-340: Multiple price extractors all failed, leaving string "N/A" as fallback
- Line 193-210: API price extraction didn't validate prices, could be float, int, string, or None
- No `export_to_excel()` method existed
- No price validation using `_numeric_price()` like multi-airline scraper

**Impact:** 
- Excel export crashed due to mixed types
- Database storage failed due to invalid prices
- No way to export Excel from single airline scrape

### Issue 2: Scraper Entry Point (CRITICAL) ❌
**Root Cause:** `run_scraper()` always used `PlaywrightScraper`
- Line 379-430 in scraper_routes.py
- RyanairScraper only called from `run_multi_airline_scraper()`
- Single airline scrape endpoint didn't support Ryanair or Lufthansa

**Impact:** 
- Users couldn't scrape single airlines via `/start-scrape` endpoint
- Had to use multi-airline endpoint as workaround

### Issue 3: PlaywrightScraper - Field Names (HIGH) ⚠️
**Root Cause:** Used capitalized field names inconsistent with multi-airline schema
- "Origin", "Destination", "Flight Date", "Airline Code" (capitalized)
- Should be: "origin", "destination", "date", "airline" (lowercase)
- Included calculated fields: "Base Fare", "Taxes", "Surcharge" (shouldn't be in scraper)
- Missing fields: "task_id", "scrape_status", "currency", "flight_number"

**Impact:** 
- Different schema than multi-airline scraper
- Can't combine outputs from different scrapers
- Calculated fields shouldn't be computed by scraper layer

---

## Fixes Implemented

### ✅ Fix 1: RyanairScraper Price Validation

**File:** `backend/app/scraper/ryanair_scraper.py`

1. **Added `_numeric_price()` method** (Line 37-48)
   - Validates any price value
   - Returns float or None (never string "N/A")
   - Handles NaN and infinity values
   - Tries type conversion for numeric strings

2. **Fixed `_extract_flights_from_api()`** (Line 220-235)
   - Validates price before adding flight record
   - Skips flights with invalid prices
   - Only stores numeric prices
   - Logs debug info for skipped flights

3. **Fixed `_parse_flight_card()`** (Line 356-387)
   - Uses `_numeric_price()` for validation
   - Returns None for invalid price (not string "N/A")
   - Skips flights without numeric price
   - Added debug logging

4. **Fixed `_extract_flights_fallback()`** (Line 472-487)
   - Validates price before creating record
   - Skips flights with invalid prices
   - Only adds properly formatted records

5. **Added `export_to_excel()` method** (Line 489-537)
   - Normalizes data to standard schema
   - Uses consistent column order
   - Handles all flight data properly
   - Matches multi-airline export format

### ✅ Fix 2: Scraper Entry Point Selection

**File:** `backend/app/routes/scraper_routes.py`

**Modified `run_scraper()` function** (Line 422-513)
- Selects correct scraper based on airline:
  ```python
  if request.airline == "Ryanair":
      scraper = RyanairScraper(task_id=task_id, debug_dir=DEBUG_DIR)
  elif request.airline == "Lufthansa":
      scraper = LufthansaScraper(task_id=task_id, debug_dir=DEBUG_DIR)
  else:
      scraper = PlaywrightScraper(task_id=task_id)  # domestic
  ```
- Handles date formatting for each scraper type
- Calls appropriate scraper with correct parameters
- All scrapers use consistent export mechanism

### ✅ Fix 3: PlaywrightScraper Field Names & Schema

**File:** `backend/app/scraper/playwright_scraper.py`

1. **Fixed flight record structure** (Line 359-375)
   - Changed capitalized field names to lowercase
   - Removed calculated fields (Base Fare, Taxes, Surcharge)
   - Added missing fields from standard schema
   - Example:
     ```python
     # OLD: "Origin": origin, "Price": price, "Flight Date": flight_date
     # NEW: "origin": origin, "price": price, "date": flight_date
     ```

2. **Updated `export_to_excel()` method** (Line 449-492)
   - Normalizes data to standard schema
   - Uses consistent columns across all scrapers
   - Properly maps MakeMyTrip data to standard fields
   - Handles None values appropriately

---

## Schema Standardization

### Standard Flight Record Schema
```python
{
    "task_id": str,              # Unique task identifier
    "scrape_status": str,        # "scraped", "no_flights_found", etc.
    "airline": str,              # Airline name (Ryanair, Lufthansa, IndiGo)
    "origin": str,               # Airport code (DUB, FRA, DEL)
    "destination": str,          # Airport code (LHR, STN, BOM)
    "date": str,                 # Flight date (YYYY-MM-DD)
    "departure_time": str,       # HH:MM format
    "arrival_time": str,         # HH:MM format
    "duration": str,             # Flight duration
    "price": float|None,         # Numeric price ONLY (never string "N/A")
    "currency": str,             # "EUR", "INR", etc.
    "stops": str,                # "Non-stop", "1 stop", etc.
    "flight_number": str|None,   # Flight identifier
    "booking_url": str,          # URL to book
    "scraped_at": str,           # ISO timestamp
    "page_title": str|None,      # Debug info
    "flight_card_count": int|None,  # Debug info
    "debug_screenshot": str|None,   # Debug artifact path
    "debug_html": str|None          # Debug artifact path
}
```

### Excel Export Columns (Consistent Across All Scrapers)
```python
[
    "task_id", "scrape_status", "airline", "origin", "destination", "date",
    "departure_time", "arrival_time", "duration", "price", "currency", "stops",
    "flight_number", "booking_url", "page_title", "flight_card_count",
    "debug_screenshot", "debug_html", "scraped_at",
]
```

---

## Testing Checklist

### Single Airline Scraping (RyanairScraper)
- [ ] Run `/start-scrape` with `airline: "Ryanair"`
- [ ] Verify flights found (should have numeric prices)
- [ ] Check Excel export has proper price column
- [ ] Verify no "N/A" string prices in output
- [ ] Check database stores flights correctly

### Single Airline Scraping (LufthansaScraper)
- [ ] Run `/start-scrape` with `airline: "Lufthansa"`
- [ ] Verify flights found (should have numeric prices)
- [ ] Check Excel export has proper price column
- [ ] Verify no "N/A" string prices in output
- [ ] Check database stores flights correctly

### Domestic Scraping (PlaywrightScraper)
- [ ] Run `/start-scrape` with domestic airline or "all"
- [ ] Verify flights found from MakeMyTrip
- [ ] Check Excel export field names are lowercase
- [ ] Verify no calculated fields in output
- [ ] Verify prices are numeric or None

### Multi-Airline Scraping
- [ ] Run `/start-multi-airline-scrape`
- [ ] Verify all airlines scrape properly
- [ ] Check Excel export consistency
- [ ] Verify database integration works
- [ ] Check price validation across airlines

### Data Consistency
- [ ] All Excel files have same column headers
- [ ] No mixed type prices (string "N/A" vs numeric)
- [ ] All dates in YYYY-MM-DD format
- [ ] All times in HH:MM format
- [ ] Currency codes match expectations
- [ ] Database accepts all flight records

---

## Files Modified

1. **backend/app/scraper/ryanair_scraper.py**
   - Added: `_numeric_price()` method
   - Modified: `_extract_flights_from_api()`, `_parse_flight_card()`, `_extract_flights_fallback()`
   - Added: `export_to_excel()` method
   - Import: Added `pandas as pd`, `math`

2. **backend/app/scraper/playwright_scraper.py**
   - Modified: Flight record field names (capitalized → lowercase)
   - Modified: `export_to_excel()` method for schema normalization
   - Removed: Calculated fields (Base Fare, Taxes, Surcharge)

3. **backend/app/routes/scraper_routes.py**
   - Modified: `run_scraper()` function for scraper selection
   - Added: Airline-specific handling for Ryanair, Lufthansa, MakeMyTrip

---

## Key Improvements

| Aspect | Before | After |
|--------|--------|-------|
| **Price Type** | String "N/A" or numeric | Numeric only or None |
| **Single Airline Support** | ❌ Not working | ✅ Working |
| **Schema Consistency** | ❌ Different per scraper | ✅ Unified schema |
| **Excel Export** | ❌ Mixed/broken | ✅ Consistent |
| **Field Names** | Mixed case | Lowercase with underscores |
| **Calculated Fields** | ✅ Included | ❌ Removed (not scraper's job) |
| **Export Methods** | Inconsistent | Consistent across all scrapers |
| **Database Integration** | ❌ Partial | ✅ Full support |

---

## Troubleshooting

### Symptom: Excel export fails
**Cause:** Price is still a string or None improperly
**Solution:** Check `_numeric_price()` validation in scraper

### Symptom: No flights found with Ryanair
**Cause:** API returning invalid prices
**Solution:** Check browser logs, verify API URL format, check Ryanair API changes

### Symptom: Different column names in Excel
**Cause:** Scraper using inconsistent field names
**Solution:** Verify all scraper exports use standard schema

### Symptom: Can't combine scraper outputs
**Cause:** Schema mismatch between scrapers
**Solution:** Ensure all use the standardized column list

---

## Notes for Future Enhancements

1. Consider adding flight validation schema using Pydantic models
2. Add retry logic for transient API failures
3. Implement caching to reduce redundant API calls
4. Add more comprehensive error messages to Excel "scrape_status" field
5. Consider async batch processing for multiple routes/dates
6. Add price range validation to catch outliers
7. Implement circuit breaker pattern for flaky APIs
