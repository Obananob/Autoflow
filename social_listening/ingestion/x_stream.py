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

def run_apify_x_scraper():
    """Runs scrapebase/x-twitter-posts-search on Apify."""
    if not APIFY_API_KEY:
        raise ValueError("APIFY_API_KEY is required in production mode.")

    try:
        from apify_client import ApifyClient
        client = ApifyClient(APIFY_API_KEY)
        
        safe_print("Triggering Apify X/Twitter Scraper (scrapebase/x-twitter-posts-search)...")
        run_input = {
            "startUrls": ["cold email", "LLM hallucination", "vector db reliability", "ai compliance"],
            "maxTweets": 15
        }
        
        # Start actor run asynchronously
        run = client.actor("scrapebase/x-twitter-posts-search").start(run_input=run_input)
        run_id = run.id
        dataset_id = run.default_dataset_id
        
        safe_print(f"Waiting for X scraper run {run_id} to finish...")
        client.run(run_id).wait_for_finish(timeout_secs=300)
        
        # Get dataset items
        dataset_items = list(client.dataset(dataset_id).iterate_items())
        safe_print(f"Retrieved {len(dataset_items)} tweets from Apify.")
        return [
            {
                "id": str(item.get("id", index)),
                "author": item.get("author", {}).get("username") or item.get("author", {}).get("screen_name") or item.get("screen_name") or item.get("username") or "unknown_user",
                "text": item.get("text") or item.get("full_text") or item.get("body") or "",
                "url": item.get("url") or item.get("link") or (f"https://x.com/i/web/status/{item.get('id')}" if item.get('id') else "https://x.com")
            }
            for index, item in enumerate(dataset_items)
        ]
    except Exception as e:
        safe_print(f"Apify X scraping failed: {e}")
        return []

def process_x_tweets(tweets):
    """LLM scoring, database storage, and webhook trigger on raw tweets."""
    init_db()
    for tweet in tweets:
        if not tweet.get('text'):
            continue
            
        safe_print(f"\n============================================================")
        safe_print(f"POTENTIAL X/TWITTER PAIN SIGNAL DETECTED")
        safe_print(f"Author: @{tweet['author']}")
        safe_print(f"Text: {tweet['text'][:120]}...")
        safe_print(f"URL: {tweet['url']}")
        
        # LLM analysis
        safe_print("Running LLM Intent Analysis...")
        score = analyze_post_intent(tweet['text'])
        safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
        safe_print(f"Reasoning: {score.analysis_reasoning}")
        
        # Save to database
        save_lead_signal({
            "platform": "X/Twitter",
            "source_url": tweet['url'],
            "author": tweet['author'],
            "raw_content": tweet['text'],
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
                "source": "X/Twitter",
                "author": tweet['author'],
                "text": tweet['text'],
                "url": tweet['url'],
                "score": score.total_score,
                "reasoning": score.analysis_reasoning,
                "outreach_angle": score.suggested_pitch
            })
            
        time.sleep(1)

def run_x_listener(single_run=True):
    """Entrypoint for the X/Twitter listener."""
    safe_print("initializing Autoflow X/Twitter Intelligence Tracker")
    
    if not APIFY_API_KEY:
        safe_print("Error: APIFY_API_KEY missing. Skipping X/Twitter stream in production.")
        return

    while True:
        tweets = run_apify_x_scraper()
        if tweets:
            process_x_tweets(tweets)
            
        if single_run:
            break

if __name__ == "__main__":
    run_x_listener(single_run=True)
