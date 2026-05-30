import os
import sys
import time
from dotenv import load_dotenv

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from intelligence.scorer import analyze_post_intent
from output.database import save_lead_signal, init_db
from output.n8n_sender import send_n8n_webhook

load_dotenv()

APIFY_API_KEY = os.getenv("APIFY_API_KEY")

# Prevent Windows stdout encoding exceptions
def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        import sys
        encoding = sys.stdout.encoding or 'cp1252'
        print(text.encode(encoding, errors='replace').decode(encoding))

def contains_keywords(text):
    """Filter content against keywords before LLM ingestion."""
    target_keywords = [
        "cold email", "outreach", "lead gen", "lead generation", 
        "sdr", "sales rep", "b2b sales", "pipeline", "automation",
        "hallucination", "compliance", "eu ai act", "ai governance"
    ]
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in target_keywords)

def run_apify_reddit_scraper():
    """Runs the Apify Reddit Scraper actor (easyapi/subreddit-posts-search-scraper) to gather real Reddit posts."""
    if not APIFY_API_KEY:
        raise ValueError("APIFY_API_KEY is required in production mode.")

    try:
        from apify_client import ApifyClient
        client = ApifyClient(APIFY_API_KEY)
        
        safe_print("Triggering Apify Reddit Scraper (easyapi/subreddit-posts-search-scraper)...")
        run_input = {
            "query": '"cold email" OR "sdr" OR "lead gen" OR "hallucination" OR "ai governance" OR "eu ai act"',
            "maxItems": 30,
            "sort": "new",
            "time": "week"
        }
        
        # Start actor run asynchronously
        run = client.actor("easyapi/subreddit-posts-search-scraper").start(run_input=run_input)
        run_id = run.id
        dataset_id = run.default_dataset_id
        
        safe_print(f"Waiting for Reddit scraper run {run_id} to finish...")
        client.run(run_id).wait_for_finish(timeout_secs=300)
        
        # Retrieve whatever items exist in the dataset (even on fail/timeout)
        dataset_items = list(client.dataset(dataset_id).iterate_items())
        safe_print(f"Retrieved {len(dataset_items)} posts from Apify Reddit Scraper.")
        
        return [
            {
                "author": item.get("author") or "unknown_user",
                "title": item.get("title", ""),
                "text": item.get("selfText") or item.get("body") or "",
                "url": f"https://reddit.com{item.get('permalink')}" if item.get('permalink') else item.get('url', 'https://reddit.com')
            }
            for item in dataset_items
        ]
    except Exception as e:
        safe_print(f"Apify Reddit scraping failed: {e}")
        return []

def process_reddit_posts(posts):
    """Scores, saves, and notifies for a list of Reddit posts."""
    init_db()
    for post in posts:
        full_text = f"{post['title']}\n{post['text']}"
        
        # Keyword filter check
        if contains_keywords(full_text):
            safe_print(f"\n============================================================")
            safe_print(f"POTENTIAL REDDIT PAIN SIGNAL DETECTED")
            safe_print(f"Author: u/{post['author']}")
            safe_print(f"Title: {post['title']}")
            safe_print(f"URL: {post['url']}")
            
            # Intent analysis
            safe_print("Running LLM Intent Analysis...")
            score = analyze_post_intent(full_text)
            safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
            safe_print(f"Reasoning: {score.analysis_reasoning}")
            
            # Save to database
            save_lead_signal({
                "platform": "Reddit",
                "source_url": post['url'],
                "author": post['author'],
                "raw_content": full_text,
                "pain_score": score.pain_score,
                "intent_score": score.intent_score,
                "relevance_score": score.relevance_score,
                "total_score": score.total_score,
                "is_high_intent": score.is_high_intent,
                "suggested_pitch": score.suggested_pitch,
                "analysis_reasoning": score.analysis_reasoning
            })
            
            # Send webhook alert for high-intent signals
            if score.is_high_intent:
                safe_print("--> HIGH INTENT LEAD! Triggering n8n webhook...")
                send_n8n_webhook({
                    "source": "Reddit",
                    "author": post['author'],
                    "title": post['title'],
                    "text": post['text'],
                    "url": post['url'],
                    "score": score.total_score,
                    "reasoning": score.analysis_reasoning,
                    "outreach_angle": score.suggested_pitch
                })
                
            time.sleep(1)
 
def run_reddit_listener(single_run=True):
    """Entrypoint for the Reddit listener."""
    safe_print("initializing Autoflow Reddit Tracker")
    
    if not APIFY_API_KEY:
        safe_print("Error: APIFY_API_KEY missing. Skipping Reddit stream in production.")
        return
 
    while True:
        posts = run_apify_reddit_scraper()
        if posts:
            process_reddit_posts(posts)
            
        if single_run:
            break
            
        # Poll every 10 minutes in background loop
        safe_print("\nSleeping for 10 minutes before next Reddit scan...")
        time.sleep(600)

if __name__ == "__main__":
    run_reddit_listener(single_run=True)
