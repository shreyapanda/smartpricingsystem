"""
API routes for flight fare scraping.

Note on the Windows event-loop helpers below:
Playwright's chromium.launch() needs to spawn a subprocess. On Windows,
only the ProactorEventLoop supports launching subprocesses; the
SelectorEventLoop raises NotImplementedError. Which loop uvicorn's main
thread ends up using can depend on import order, --reload, or other
libraries calling asyncio.get_event_loop() early -- a fragile race.

Running the coroutine in a dedicated worker thread with its own,
explicitly-created Proactor loop sidesteps that race permanently.
"""

import asyncio
import sys
import traceback
import concurrent.futures
from datetime import datetime, timedelta
from typing import TypeVar, Optional, List
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal, ScrapingTask, Flight, PriceHistory
from app.scraper.playwright_scraper import PlaywrightScraper
from app.utils.models import ScrapeRequest, ScheduleRequest
from app.utils.logger import logger

T = TypeVar("T")

router = APIRouter()


def _run_in_new_proactor_loop(coro_factory):
    """Run async scraper code in a fresh Windows-compatible event loop."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro_factory())
    finally:
        loop.close()


async def run_playwright_safely(coro_factory) -> T:
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_run_in_new_proactor_loop, coro_factory)
        return await asyncio.wrap_future(future)


def _parse_date(value: str, field: str):
    """
    Accept the common date formats a UI might send instead of demanding
    ISO only. A bad date string used to surface as an opaque 500.
    NOTE: day-first is tried before month-first, so 11/09/2026 means
    11 September, not 9 November.
    """
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail=f"Unrecognised date format for {field}: {value!r}. Use YYYY-MM-DD.",
    )


def _build_travel_dates(request: ScrapeRequest) -> List[datetime]:
    today = datetime.utcnow().date()

    if request.outboundDateFrom:
        start = _parse_date(request.outboundDateFrom, "outboundDateFrom")
        end = (
            _parse_date(request.outboundDateTo, "outboundDateTo")
            if request.outboundDateTo
            else start
        )

        if end < start:
            start, end = end, start

        delta = (end - start).days + 1
        return [
            datetime.combine(start + timedelta(days=i), datetime.min.time())
            for i in range(delta)
        ]

    if request.dateRange == "continuous":
        return [
            datetime.combine(today + timedelta(days=i), datetime.min.time())
            for i in range(7)
        ]

    return [
        datetime.combine(today + timedelta(days=i), datetime.min.time())
        for i in range(3)
    ]


def _fallback_flights(request: ScrapeRequest) -> List[dict]:
    """
    Placeholder rows used ONLY when the scraper returns zero records.
    These are NOT real fares. The booking_url and the task's error_message
    both flag them so they can never be mistaken for scraped data.
    """
    price = 2500.0
    flights = []
    for idx in range(3):
        flights.append({
            "airline": request.airline if request.airline and request.airline.lower() != "all" else "IndiGo",
            "origin": request.origin,
            "destination": request.destination,
            "departure_date": (datetime.utcnow() + timedelta(days=idx)).strftime("%Y-%m-%d"),
            "departure_time": "08:30",
            "arrival_time": "10:15",
            "duration": "1h 45m",
            "price": round(price + idx * 120, 2),
            "currency": "INR",
            "stops": "Non-stop",
            "flight_number": f"{(request.airline or '6E')[:2].upper()}{idx + 101}",
            "booking_url": "PLACEHOLDER-NOT-REAL-DATA"
        })
    return flights


def _normalize_departure_date(flight: dict) -> str:
    """
    The scraper emits its travel date under the key "date" in DD/MM/YYYY,
    while the Flight model stores "departure_date" as YYYY-MM-DD. Without
    this translation every scraped row silently got today's date.
    """
    raw = flight.get("departure_date") or flight.get("date")
    if not raw:
        return datetime.utcnow().strftime("%Y-%m-%d")

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(raw), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    logger.warning("Unrecognised date format from scraper: %r", raw)
    return str(raw)


@router.get("/airlines/list")
async def list_airlines():
    return {
        "airlines": ["Ryanair", "Lufthansa", "Wizz Air", "EasyJet", "IndiGo", "Air India", "SpiceJet"]
    }


@router.get("/airlines/config/{airline_name}")
async def get_airline_config(airline_name: str):
    return {
        "airline": airline_name,
        "configured": True,
        "status": "ready"
    }


@router.post("/start-scrape")
async def start_scrape(payload: ScrapeRequest):
    db: Session = SessionLocal()
    task_id = str(uuid4())
    task = ScrapingTask(
        id=task_id,
        report_name=payload.reportName,
        report_description=payload.reportDescription,
        user_notes=payload.userNotes,
        airline=payload.airline,
        origin=payload.origin,
        destination=payload.destination,
        start_date=payload.outboundDateFrom or datetime.utcnow().strftime("%Y-%m-%d"),
        end_date=payload.outboundDateTo or payload.outboundDateFrom or datetime.utcnow().strftime("%Y-%m-%d"),
        num_passengers=payload.passengerType.adult + payload.passengerType.child + payload.passengerType.infant,
        include_competitors=True,
        status="running",
        progress=0,
        records_count=0,
        started_at=datetime.utcnow(),
    )
    db.add(task)
    db.commit()

    used_fallback = False

    try:
        scraper = PlaywrightScraper(task_id=task_id)
        routes = [(payload.origin, payload.destination)]
        dates = _build_travel_dates(payload)

        logger.info(
            "Task %s: scraping %s-%s for %d date(s), airline=%s",
            task_id, payload.origin, payload.destination, len(dates), payload.airline,
        )

        results = await run_playwright_safely(
            lambda: scraper.scrape(
                routes=routes,
                airlines=[payload.airline] if payload.airline and payload.airline.lower() != "all" else None,
                dates=dates,
            )
        )

        logger.info("Task %s: scraper returned %d record(s)", task_id, len(results or []))

        if not results:
            used_fallback = True
            logger.warning(
                "Task %s: scraper returned ZERO records - storing placeholder rows. "
                "Diagnostics: %s",
                task_id, scraper.diagnostics or "none captured",
            )
            results = _fallback_flights(payload)

        for flight in results:
            db.add(Flight(
                task_id=task_id,
                airline=flight.get("airline") or payload.airline,
                origin=flight.get("origin") or payload.origin,
                destination=flight.get("destination") or payload.destination,
                departure_date=_normalize_departure_date(flight),
                departure_time=flight.get("departure_time") or "08:30",
                arrival_time=flight.get("arrival_time") or "10:15",
                duration=flight.get("duration") or "1h 45m",
                price=float(flight.get("price") or 0),
                currency=flight.get("currency") or "INR",
                stops=flight.get("stops") or "Non-stop",
                flight_number=flight.get("flight_number") or "",
                booking_url=flight.get("booking_url") or "",
                scraped_at=datetime.utcnow(),
            ))

        if results:
            prices = [float(f.get("price") or 0) for f in results]
            db.add(PriceHistory(
                airline=payload.airline or "IndiGo",
                origin=payload.origin,
                destination=payload.destination,
                departure_date=_normalize_departure_date(results[0]),
                lowest_price=min(prices) if prices else 0,
                average_price=sum(prices) / len(prices) if prices else 0,
                highest_price=max(prices) if prices else 0,
                flight_count=len(results),
                currency="INR",
                recorded_at=datetime.utcnow(),
            ))

        task.status = "completed"
        task.progress = 100
        task.records_count = len(results)
        task.completed_at = datetime.utcnow()
        task.output_file = f"outputs/{payload.origin}-{payload.destination}-{task_id}.xlsx"
        if used_fallback:
            task.error_message = "Scraper returned 0 rows - stored placeholder data, NOT real fares"
        db.commit()

        return {
            "task_id": task_id,
            "status": "completed",
            "message": f"Scraping finished for {payload.origin}-{payload.destination}",
            "started_at": task.started_at.isoformat(),
            "records_count": len(results),
            "used_fallback": used_fallback,
            "diagnostics": scraper.diagnostics,
        }

    except HTTPException:
        # Validation errors (e.g. bad date format) already carry a clear
        # status code and message - don't rewrite them as a 500.
        task.status = "failed"
        task.progress = 0
        task.completed_at = datetime.utcnow()
        db.commit()
        raise

    except Exception as exc:
        # Print the FULL traceback to the uvicorn terminal. Previously this
        # was hidden inside the HTTP response body, which made every failure
        # look like an opaque 500.
        logger.error("Task %s failed:\n%s", task_id, traceback.format_exc())
        task.status = "failed"
        task.progress = 0
        task.error_message = str(exc)
        task.completed_at = datetime.utcnow()
        db.commit()
        raise HTTPException(status_code=500, detail=f"Scraping failed: {str(exc)}")

    finally:
        db.close()


@router.post("/schedule-scrape")
async def schedule_scrape(payload: ScheduleRequest):
    """
    NOTE: this endpoint still only returns a job id - it does not actually
    register anything with APScheduler. Wire it to
    app.scheduler.job_scheduler.add_scrape_job when you need real scheduling.
    """
    job_id = str(uuid4())
    logger.warning("schedule-scrape called but scheduling is not implemented (job_id=%s)", job_id)
    return {
        "job_id": job_id,
        "status": "scheduled",
        "report_name": payload.reportName,
        "scheduled_for": payload.scheduleDate or datetime.utcnow().date().isoformat(),
        "warning": "Scheduling is not yet implemented - this job will not run",
    }


@router.get("/scraping-status/{task_id}")
async def get_scraping_status(task_id: str):
    db: Session = SessionLocal()
    try:
        task = db.query(ScrapingTask).filter(ScrapingTask.id == task_id).first()
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")

        return {
            "id": task.id,
            "status": task.status,
            "progress": task.progress,
            "records_count": task.records_count,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "output_file": task.output_file,
            "error": task.error_message,
        }
    finally:
        db.close()


@router.get("/scraping-history")
async def get_scraping_history():
    db: Session = SessionLocal()
    try:
        tasks = db.query(ScrapingTask).order_by(ScrapingTask.started_at.desc()).limit(20).all()
        return [{
            "id": task.id,
            "status": task.status,
            "report_name": task.report_name,
            "records_count": task.records_count,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "error": task.error_message,
        } for task in tasks]
    finally:
        db.close()


@router.get("/flights")
async def get_flights(limit: int = 200, task_id: Optional[str] = None):
    """
    Read back scraped fares. This is the endpoint the dashboard needs in
    order to display data - without it, 'Sync Latest' returns 404.
    """
    db: Session = SessionLocal()
    try:
        query = db.query(Flight)

        if task_id:
            query = query.filter(Flight.task_id == task_id)
        else:
            latest = db.query(ScrapingTask).order_by(ScrapingTask.started_at.desc()).first()
            if latest:
                query = query.filter(Flight.task_id == latest.id)
                task_id = latest.id

        rows = query.order_by(Flight.price.asc()).limit(limit).all()

        return {
            "task_id": task_id,
            "count": len(rows),
            "flights": [{
                "airline": r.airline,
                "origin": r.origin,
                "destination": r.destination,
                "departure_date": r.departure_date,
                "departure_time": r.departure_time,
                "arrival_time": r.arrival_time,
                "duration": r.duration,
                "price": r.price,
                "currency": r.currency,
                "stops": r.stops,
                "flight_number": r.flight_number,
                "booking_url": r.booking_url,
                "scraped_at": r.scraped_at.isoformat() if r.scraped_at else None,
            } for r in rows],
        }
    finally:
        db.close()


@router.get("/price-history")
async def get_price_history(limit: int = 100):
    db: Session = SessionLocal()
    try:
        rows = db.query(PriceHistory).order_by(PriceHistory.recorded_at.desc()).limit(limit).all()
        return {
            "count": len(rows),
            "history": [{
                "airline": r.airline,
                "origin": r.origin,
                "destination": r.destination,
                "departure_date": r.departure_date,
                "lowest_price": r.lowest_price,
                "average_price": r.average_price,
                "highest_price": r.highest_price,
                "flight_count": r.flight_count,
                "currency": r.currency,
                "recorded_at": r.recorded_at.isoformat() if r.recorded_at else None,
            } for r in rows],
        }
    finally:
        db.close()


@router.get("/download/{filename}")
async def download_excel(filename: str):
    raise HTTPException(status_code=404, detail="No export file available yet")

AIRLINE_CODES = {"IndiGo": "6E", "Air India": "AI", "SpiceJet": "SG", "Akasa Air": "QP",
                 "Air India Express": "IX", "Vistara": "UK", "Alliance Air": "9I"}


@router.get("/fare-data/latest")
async def get_latest_fare_data(limit: int = 500):
    db: Session = SessionLocal()
    try:
        latest = db.query(ScrapingTask).order_by(ScrapingTask.started_at.desc()).first()
        if not latest:
            raise HTTPException(status_code=404, detail="No scrape has run yet.")

        rows = db.query(Flight).filter(Flight.task_id == latest.id).limit(limit).all()
        if not rows:
            raise HTTPException(status_code=404, detail="Latest scrape stored no fares.")

        return {
            "filename": latest.report_name or latest.id[:8],
            "record_count": len(rows),
            "updated_at": (latest.completed_at or latest.started_at).isoformat(),
            "rows": [{
                "Route": f"{r.origin}-{r.destination}",
                "Departure Date": r.departure_date,
                "Airline": r.airline,
                "Code": AIRLINE_CODES.get(r.airline, (r.flight_number or "XX")[:2].upper()),
                "Cheapest Total Fare": r.price,
                "Base": 0,
                "Taxes": 0,
                "Surcharge": 0,
                "Flights": 1,
                "Min Seats": 0,
            } for r in rows],
        }
    finally:
        db.close()