from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db, CompanyUpdate
from app.scraper.announcements.fetch_all import fetch_all_sources
from app.scraper.announcements.classifier import is_relevant
from app.utils.announcement_sources import ANNOUNCEMENT_SOURCES

router = APIRouter()

@router.post("/announcements/run-now")
async def run_announcements_now(db: Session = Depends(get_db)):
    items = fetch_all_sources(ANNOUNCEMENT_SOURCES)
    saved = 0
    for item in items:
        if is_relevant(item["title"]):
            db.merge(CompanyUpdate(**item))
            saved += 1
    db.commit()
    return {
        "total_fetched": len(items),
        "saved_relevant": saved
    }

@router.get("/announcements/today")
async def get_todays_announcements(limit: int = 50, db: Session = Depends(get_db)):
    updates = db.query(CompanyUpdate).order_by(CompanyUpdate.scraped_at.desc()).limit(limit).all()
    return {"count": len(updates), "updates": updates}