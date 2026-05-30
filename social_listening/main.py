import os
import sys
import asyncio
import traceback
from dotenv import load_dotenv

# Ensure root directory is in sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from output.database import init_db

# Import ingestion runners
from ingestion.reddit_stream import run_reddit_listener
from ingestion.hn_stream import run_hn_listener
from ingestion.github_stream import run_github_listener
from ingestion.rss_stream import run_rss_listener
from ingestion.x_stream import run_x_listener
from ingestion.linkedin_stream import run_linkedin_listener

load_dotenv()

async def run_safe(name: str, func):
    """Executes a scraper function synchronously in a separate thread and catches crashes."""
    print(f"\n[ORCHESTRATOR] Starting single sweep for {name}...")
    try:
        await asyncio.to_thread(func)
        print(f"[ORCHESTRATOR] {name} sweep completed successfully.")
    except Exception as e:
        print(f"[ORCHESTRATOR ERROR] {name} sweep crashed: {e}")
        traceback.print_exc()

async def main():
    print("="*60)
    print("STARTING AUTOFLOW SOCIAL LISTENING AGENT SWEEP")
    print("="*60)
    
    # Initialize the database
    init_db()
    
    # Run all scrapers concurrently in separate threads
    await asyncio.gather(
        run_safe("HackerNews", run_hn_listener),
        run_safe("GitHub", run_github_listener),
        run_safe("RSS", run_rss_listener),
        run_safe("Reddit", lambda: run_reddit_listener(single_run=True)),
        run_safe("X/Twitter", lambda: run_x_listener(single_run=True)),
        run_safe("LinkedIn", lambda: run_linkedin_listener(single_run=True))
    )
    print("\n" + "="*60)
    print("AUTOFLOW SOCIAL LISTENING AGENT SWEEP COMPLETE")
    print("="*60)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[ORCHESTRATOR] Sweep stopped by user.")
