# 🚀 Quick Start: Test Lufthansa with CAPTCHA Handling

## What's New ✨

Your Lufthansa scraper now has **intelligent CAPTCHA detection and handling**:
- ✅ Stealth mode to hide automation
- ✅ Automatic CAPTCHA detection
- ✅ Smart retry logic with delays
- ✅ Fallback to API method
- ✅ Debug snapshots for troubleshooting

---

## Quick Test (5 minutes)

### 1. Install Latest Dependencies
```bash
cd backend
pip install -r requirements.txt  # Includes new aiohttp
python -m playwright install chromium
```

### 2. Run Test with Lufthansa
```bash
cd backend
python test_ryanair.py
```

**Expected output:**
```
✓ Airline configuration loaded
✓ Database initialized
✓ Ryanair scraping: Found X flights
✓ Lufthansa scraping: Found X flights (or CAPTCHA fallback)
```

### 3. Check Results
```bash
# View debug output if CAPTCHA was hit
ls backend/outputs/debug/

# Check logs
tail -f backend/logs/scraper.log
```

---

## If You Hit CAPTCHA ⚠️

The system will:

1. **Detect it automatically** 🔍
   ```
   [WARNING] CAPTCHA keyword 'verify' detected
   ```

2. **Wait intelligently** ⏱️
   ```
   [WARNING] CAPTCHA detected. Waiting 30-60 seconds...
   ```

3. **Retry automatically** 🔄
   ```
   [INFO] Scraping FRA->LHR (attempt 1/2)
   [INFO] Scraping FRA->LHR (attempt 2/2)
   ```

4. **Fallback gracefully** 📡
   ```
   [INFO] Using fallback API scrape
   ```

---

## Debug CAPTCHA Issues

### See What Happened
```bash
# View screenshot of CAPTCHA page
open backend/outputs/debug/*_captcha*.png

# View HTML of blocked page
cat backend/outputs/debug/*_captcha*.html

# Search logs for CAPTCHA
grep -i captcha backend/logs/scraper.log
```

### Get More Information
```bash
# Run with visible browser (to watch it happen)
cd backend

python -c "
import asyncio
from app.scraper.lufthansa_scraper import LufthansaScraper

async def test():
    scraper = LufthansaScraper(headless=False)  # ← Shows browser
    flights = await scraper.scrape(
        routes=[{'origin': 'FRA', 'destination': 'LHR'}],
        start_date='2026-06-05'
    )
    print(f'Found {len(flights)} flights')

asyncio.run(test())
"
```

---

## Common Scenarios

### Scenario 1: Ryanair Works ✅, Lufthansa Blocked ⚠️
**This is expected.** Lufthansa has stronger protection.

**Try:**
1. Use `headless=False` to see what's happening
2. Check if screenshot shows CAPTCHA
3. Wait an hour and retry (IP cooldown)
4. Try from different network/VPN

### Scenario 2: Works First Time
**Great!** You either:
- Got lucky (CAPTCHA rotates randomly)
- Have a clean IP address
- Are accessing from a trusted location

### Scenario 3: Consistent Failures
**Normal.** Try:
1. Switch to Ryanair for your use case
2. Use `headless=False` for manual intervention
3. Implement VPN/proxy rotation (see CAPTCHA_HANDLING_GUIDE.md)

---

## API Endpoint for Scraping

Use the frontend dashboard or API directly:

```bash
# Start a scrape with CAPTCHA handling
curl -X POST http://localhost:8000/api/start-multi-airline-scrape \
  -H "Content-Type: application/json" \
  -d '{
    "reportName": "Lufthansa_Test",
    "airline": "Lufthansa",
    "origin": "FRA",
    "destination": "LHR",
    "startDate": "2026-06-01",
    "includeCompetitors": false
  }'

# Check status
curl http://localhost:8000/api/scraping-status/{task_id}

# Get results
curl http://localhost:8000/api/flights/history/{task_id}
```

---

## Configuration Options

### For Testing (Visible Browser)
```bash
# Set env variable
export MULTI_AIRLINE_HEADLESS=false

# Then run
python test_ryanair.py
```

### For Production (Headless)
```bash
# Default - headless mode
export MULTI_AIRLINE_HEADLESS=true

python main.py
```

---

## Monitoring the Scrape

### Terminal 1: Backend
```bash
cd backend
python main.py
# Backend running on http://localhost:8000
```

### Terminal 2: Watch Logs
```bash
tail -f backend/logs/scraper.log
```

### Terminal 3: Monitor Debug Files
```bash
watch -n 2 'ls -lt backend/outputs/debug/ | head -3'
```

### Terminal 4: Frontend
```bash
cd frontend
npm start
# Open http://localhost:3000
```

---

## Troubleshooting Flow

```
Is Ryanair working?
  ├─ YES → Ryanair is good
  │   ├─ Try Lufthansa
  │   │   ├─ Got flights? → Success! ✅
  │   │   └─ CAPTCHA? → Expected, use fallback or try later ⏱️
  │   └─ Check debug files for insight
  │
  └─ NO → Issue with scraper setup
      ├─ Check Playwright installed
      ├─ Check logs for errors
      └─ Verify internet connection
```

---

## What Changed in Code

### New Classes/Methods
- `LufthansaScraper._check_for_captcha()` - Detects CAPTCHA pages
- `LufthansaScraper._fallback_api_scrape()` - Alternative method
- `LufthansaScraper._inject_stealth_scripts()` - Hide automation
- `LufthansaScraper._get_launch_options()` - Browser setup
- `LufthansaScraper._get_context_options()` - Realistic headers

### Enhanced Features
- User agent rotation (6 agents)
- Realistic delays (2-8 seconds)
- CAPTCHA keyword detection
- Exponential backoff retry
- Debug snapshots (screenshots + HTML)
- API fallback support

### New Dependency
- `aiohttp==3.8.5` - For async HTTP requests

---

## Next Steps

1. ✅ Test with Ryanair (should work)
2. ⏳ Test with Lufthansa (may hit CAPTCHA)
3. 📊 Use frontend dashboard for full testing
4. 🔍 Check debug files if issues
5. 📚 Read CAPTCHA_HANDLING_GUIDE.md for deep dive

---

## Questions?

- Check logs: `backend/logs/scraper.log`
- View debug: `backend/outputs/debug/*.png`
- Read guide: `CAPTCHA_HANDLING_GUIDE.md`
- Test manually: Use browser `headless=False`
- API docs: `http://localhost:8000/docs`

---

**Version:** 2.0.0 (CAPTCHA Enhanced)  
**Status:** Ready to test ✅
