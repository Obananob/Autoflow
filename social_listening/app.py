import os
import sys
import asyncio
from datetime import datetime
from typing import Dict, Any
from fastapi import FastAPI, BackgroundTasks, HTTPException
from pydantic import BaseModel

# Ensure project root is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from social_listening.output.database import SessionLocal, LeadSignal, init_db
from social_listening.ingestion.hn_stream import run_hn_listener
from social_listening.ingestion.github_stream import run_github_listener
from social_listening.ingestion.rss_stream import run_rss_listener
from social_listening.ingestion.reddit_stream import run_reddit_listener
from social_listening.ingestion.x_stream import run_x_listener
from social_listening.ingestion.linkedin_stream import run_linkedin_listener

# Stats tracker for scraping sweeps
WORKER_STATS: Dict[str, Dict[str, Any]] = {
    "HackerNews": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
    "GitHub": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
    "RSS": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
    "Reddit": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
    "X/Twitter": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
    "LinkedIn": {"status": "idle", "last_run": None, "runs_count": 0, "errors_count": 0},
}

# Lifespan context manager for DB schema initialization
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="Autoflow Social Listening Agent API",
    description="Microservice for B2B buyer pain point social monitoring",
    version="1.0.0",
    lifespan=lifespan
)

async def execute_trigger_all_concurrently():
    """Runs all 6 scrapers concurrently in separate threads to avoid blocking."""
    runners = [
        ("HackerNews", run_hn_listener),
        ("GitHub", run_github_listener),
        ("RSS", run_rss_listener),
        ("Reddit", lambda: run_reddit_listener(single_run=True)),
        ("X/Twitter", lambda: run_x_listener(single_run=True)),
        ("LinkedIn", lambda: run_linkedin_listener(single_run=True))
    ]
    
    async def run_one(name: str, func):
        WORKER_STATS[name]["status"] = "running"
        WORKER_STATS[name]["last_run"] = datetime.utcnow().isoformat()
        try:
            print(f"[MANUAL TRIGGER] Starting {name}...")
            # Offload sync scraper functions to worker threads to avoid blocking the event loop
            await asyncio.to_thread(func)
            WORKER_STATS[name]["runs_count"] += 1
            WORKER_STATS[name]["status"] = "idle"
            print(f"[MANUAL TRIGGER] {name} sweep finished.")
        except Exception as e:
            WORKER_STATS[name]["errors_count"] += 1
            WORKER_STATS[name]["status"] = "error"
            WORKER_STATS[name]["last_error"] = str(e)
            print(f"[MANUAL TRIGGER ERROR] {name} failed: {e}")

    await asyncio.gather(*(run_one(name, func) for name, func in runners))

@app.get("/health")
def health_check():
    """DB-ping healthcheck endpoint."""
    db_ok = False
    try:
        from sqlalchemy import text
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db_ok = True
        db.close()
    except Exception as e:
        print(f"[HEALTH CHECK ERROR] Database connection failed: {e}")
    
    if not db_ok:
        raise HTTPException(status_code=500, detail="Database connection failing")
        
    return {
        "status": "healthy",
        "database": "connected",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/status")
def get_status():
    """Exposes real-time stats of the scraping sweeps."""
    return {
        "agent": "social_listening",
        "workers": WORKER_STATS
    }

@app.post("/trigger")
def trigger_ingestion(background_tasks: BackgroundTasks):
    """Triggers an immediate, on-demand concurrent sweep across all platforms."""
    background_tasks.add_task(execute_trigger_all_concurrently)
    return {"message": "Scrape trigger initiated across all 6 streams in the background."}

@app.get("/leads")
def get_leads(limit: int = 20):
    """Fetches recently scraped lead signals from database."""
    db = SessionLocal()
    try:
        leads = db.query(LeadSignal).order_by(LeadSignal.created_at.desc()).limit(limit).all()
        return [
            {
                "id": lead.id,
                "platform": lead.platform,
                "source_url": lead.source_url,
                "author": lead.author,
                "raw_content": lead.raw_content[:200] + "..." if len(lead.raw_content) > 200 else lead.raw_content,
                "total_score": lead.total_score,
                "is_high_intent": lead.is_high_intent,
                "suggested_pitch": lead.suggested_pitch,
                "analysis_reasoning": lead.analysis_reasoning,
                "created_at": lead.created_at.isoformat()
            }
            for lead in leads
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database fetch error: {e}")
    finally:
        db.close()
