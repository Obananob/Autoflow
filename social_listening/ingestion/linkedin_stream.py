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

def run_apify_linkedin_scraper():
    """Runs apimaestro/linkedin-posts-search-scraper-no-cookies on Apify."""
    if not APIFY_API_KEY:
        raise ValueError("APIFY_API_KEY is required in production mode.")

    try:
        from apify_client import ApifyClient
        client = ApifyClient(APIFY_API_KEY)
        
        safe_print("Triggering Apify LinkedIn Scraper (apimaestro/linkedin-posts-search-scraper-no-cookies)...")
        # Querying LinkedIn posts via keyword search
        run_input = {
            "keyword": '"cold email" OR "sdr" OR "lead gen" OR "hallucination" OR "ai governance" OR "eu ai act"',
            "sort_type": "date_posted",
            "date_filter": "past-week",
            "total_posts": 15
        }
        
        # Start actor run asynchronously
        run = client.actor("apimaestro/linkedin-posts-search-scraper-no-cookies").start(run_input=run_input)
        run_id = run.id
        dataset_id = run.default_dataset_id
        
        safe_print(f"Waiting for LinkedIn scraper run {run_id} to finish...")
        client.run(run_id).wait_for_finish(timeout_secs=300)
        
        dataset_items = list(client.dataset(dataset_id).iterate_items())
        safe_print(f"Retrieved {len(dataset_items)} posts from Apify LinkedIn Scraper.")
        return [
            {
                "id": str(item.get("id", index)),
                "author": item.get("authorName") or item.get("author", {}).get("name") or item.get("author_name") or "unknown_user",
                "text": item.get("text") or item.get("body") or "",
                "url": item.get("postUrl") or item.get("url") or (f"https://www.linkedin.com/feed/update/{item.get('id')}" if item.get('id') else "https://www.linkedin.com")
            }
            for index, item in enumerate(dataset_items)
        ]
    except Exception as e:
        safe_print(f"Apify LinkedIn scraping failed: {e}")
        return []

def process_linkedin_posts(posts):
    """LLM scoring, database storage, and webhook trigger on raw posts."""
    init_db()
    for post in posts:
        if not post.get('text'):
            continue
            
        safe_print(f"\n============================================================")
        safe_print(f"POTENTIAL LINKEDIN PAIN SIGNAL DETECTED")
        safe_print(f"Author: {post['author']}")
        safe_print(f"Text: {post['text'][:120]}...")
        safe_print(f"URL: {post['url']}")
        
        # LLM analysis
        safe_print("Running LLM Intent Analysis...")
        score = analyze_post_intent(post['text'])
        safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
        safe_print(f"Reasoning: {score.analysis_reasoning}")
        
        # Save to database
        save_lead_signal({
            "platform": "LinkedIn",
            "source_url": post['url'],
            "author": post['author'],
            "raw_content": post['text'],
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
                "source": "LinkedIn",
                "author": post['author'],
                "text": post['text'],
                "url": post['url'],
                "score": score.total_score,
                "reasoning": score.analysis_reasoning,
                "outreach_angle": score.suggested_pitch
            })
            
        time.sleep(1)

def run_linkedin_listener(single_run=True):
    """Entrypoint for the LinkedIn listener."""
    safe_print("initializing Autoflow LinkedIn Tracker")
    
    if not APIFY_API_KEY:
        safe_print("Error: APIFY_API_KEY missing. Skipping LinkedIn stream in production.")
        return

    while True:
        posts = run_apify_linkedin_scraper()
        if posts:
            process_linkedin_posts(posts)
            
        if single_run:
            break

if __name__ == "__main__":
    run_linkedin_listener(single_run=True)
