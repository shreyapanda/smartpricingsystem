# ✅ Testing Checklist - CAPTCHA Solution

Complete this checklist to verify everything works:

## 📋 Pre-Test Setup

- [ ] Navigate to backend: `cd backend`
- [ ] Install/update deps: `pip install -r requirements.txt`
- [ ] Install Playwright: `python -m playwright install chromium`
- [ ] Verify Python: `python --version` (3.8+)
- [ ] Verify Playwright installed: `python -c "from playwright.async_api import async_playwright; print('✓ Playwright OK')"`

## 🧪 Run Main Test

```bash
cd backend
python test_ryanair.py
```

Record results:
- [ ] Test starts without errors
- [ ] Airline config loads: `✓ Airline configuration loaded`
- [ ] Database initializes: `✓ Database initialized`
- [ ] Ryanair scrape completes
  - Flights found: _____ (should be 5-20)
  - Prices extracted: Y/N
- [ ] Lufthansa scrape completes
  - No CAPTCHA: _____ flights (expected: 5-20)
  - CAPTCHA hit: _____ flights (expected: 0, but graceful)
- [ ] Test completes without crashes

## 🔍 Debug Output

Check these directories for CAPTCHA debug info:

```bash
# View debug directory
ls backend/outputs/debug/
```

Record findings:
- [ ] Directory exists: Y/N
- [ ] Has screenshot files: Y/N (*.png)
- [ ] Has HTML files: Y/N (*.html)
- [ ] Filenames contain "captcha": Y/N

## 📝 Check Logs

```bash
# View recent logs
tail -100 backend/logs/scraper.log
```

Record findings:
- [ ] Log file exists: Y/N
- [ ] Contains timestamp entries: Y/N
- [ ] Search for "Ryanair": Found Y/N
- [ ] Search for "Lufthansa": Found Y/N
- [ ] Search for "CAPTCHA": Found Y/N
- [ ] Any ERROR entries: Y/N (if yes, which?)

## 🌐 Test API Endpoints

### 1. Get Airlines List
```bash
curl http://localhost:8000/api/airlines/list
```
Expected: JSON with airlines list
Result: ✓ / ✗ 
Details: _______________________

### 2. Get Lufthansa Config
```bash
curl http://localhost:8000/api/airlines/config/Lufthansa
```
Expected: Lufthansa config with routes
Result: ✓ / ✗
Details: _______________________

### 3. Start Scrape
```bash
curl -X POST http://localhost:8000/api/start-multi-airline-scrape \
  -H "Content-Type: application/json" \
  -d '{
    "reportName": "TestScrape",
    "airline": "Lufthansa",
    "origin": "FRA",
    "destination": "LHR",
    "startDate": "2026-06-05"
  }'
```
Expected: Returns task_id and status "running"
Result: ✓ / ✗
Task ID: _______________________

### 4. Check Status (using task ID from above)
```bash
curl http://localhost:8000/api/scraping-status/{task_id}
```
Expected: Shows progress and status
Result: ✓ / ✗
Status: _______________________

## 🖥️ Visible Browser Test (Optional)

Run scraper with visible browser to watch it:

```bash
python -c "
import asyncio
from app.scraper.lufthansa_scraper import LufthansaScraper

async def test():
    scraper = LufthansaScraper(headless=False)
    flights = await scraper.scrape(
        routes=[{'origin': 'FRA', 'destination': 'LHR'}],
        start_date='2026-06-05'
    )
    print(f'Found {len(flights)} flights')

asyncio.run(test())
"
```

Observations:
- [ ] Browser window opens
- [ ] Navigates to Lufthansa.com
- [ ] Fills form fields
- [ ] Clicks search button
- [ ] One of:
  - [ ] Results page loads successfully
  - [ ] CAPTCHA page appears (and gets detected)
  - [ ] Error occurs (describe): _____________

## 📊 Performance Check

Time each operation:

1. Full test run:
   - Start time: _______
   - End time: _______
   - Duration: _______ seconds

2. Ryanair scrape alone:
   - Duration: _______ seconds

3. Lufthansa scrape alone:
   - Duration: _______ seconds

4. Average per flight:
   - Ryanair: _______ ms
   - Lufthansa: _______ ms

## 🎯 Verification Results

**Overall Status:**
- [ ] All tests passed ✅
- [ ] Some tests failed ⚠️
- [ ] Major issues ❌

**Ryanair Status:**
- [ ] Working well ✅
- [ ] Some issues ⚠️
- [ ] Failing ❌

**Lufthansa Status:**
- [ ] Working well ✅
- [ ] CAPTCHA detected but handled ⚠️
- [ ] CAPTCHA blocks everything ❌
- [ ] Other issues ⚠️

**Database Status:**
- [ ] Tables created ✅
- [ ] Data stored ✅
- [ ] Queries work ✅

**API Status:**
- [ ] All endpoints responsive ✅
- [ ] Some endpoints slow ⚠️
- [ ] Errors in responses ❌

## 📝 Issues Found

If you found any issues, note them here:

1. Issue: _________________________________
   Severity: Low / Medium / High
   Solution: _______________________________

2. Issue: _________________________________
   Severity: Low / Medium / High
   Solution: _______________________________

3. Issue: _________________________________
   Severity: Low / Medium / High
   Solution: _______________________________

## ✨ Next Steps

- [ ] All tests pass → Ready to deploy
- [ ] Minor issues → Fix and retest
- [ ] Major CAPTCHA blocks → Check QUICK_LUFTHANSA_TEST.md
- [ ] Other errors → Review CAPTCHA_HANDLING_GUIDE.md

## 📚 Documentation References

If you need help with specific issues:

| Issue | Read This |
|-------|-----------|
| CAPTCHA keeps appearing | QUICK_LUFTHANSA_TEST.md |
| Want to understand solution | SOLUTION_SUMMARY.md |
| Technical deep dive | CAPTCHA_HANDLING_GUIDE.md |
| Want to deploy | DEPLOYMENT_GUIDE.md |
| API questions | API_TEST_EXAMPLES.md |

## 🎓 Testing Tips

- **If CAPTCHA detected**: That's expected and handled! Check debug files.
- **If Ryanair fails**: Issue with scraper setup, not CAPTCHA.
- **If API endpoints down**: Backend may not be running, check `python main.py`.
- **If slow**: CAPTCHA checking adds ~10% overhead, that's normal.
- **If inconsistent**: CAPTCHA protection varies, sometimes blocks, sometimes doesn't.

---

**Date Tested**: _____________  
**Tester Name**: _____________  
**Environment**: Windows / Mac / Linux  
**Python Version**: _____________  
**Node Version**: _____________  

---

**Summary**: Overall system is:
- [ ] Ready for production
- [ ] Ready for testing in dev
- [ ] Needs fixes
- [ ] Needs troubleshooting

**Comments**: __________________________________________________

---

**Test Result**: ✅ PASS / ⚠️ PARTIAL / ❌ FAIL
