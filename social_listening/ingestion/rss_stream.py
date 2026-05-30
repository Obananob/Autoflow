import os
import sys
import time
import feedparser
from dotenv import load_dotenv

# Ensure project root is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from intelligence.scorer import analyze_post_intent
from output.database import save_lead_signal, init_db
from output.n8n_sender import send_n8n_webhook

load_dotenv()

# RSS feeds covering tech startups, funding announcements, and hiring signals
RSS_FEEDS = [
    # Funding Announcements
    "https://techcrunch.com/category/startups/feed/",
    "https://venturebeat.com/category/startups/feed/",
    # Hiring Signals / Job Boards
    "https://remoteok.com/remote-ai-jobs.rss",
    "https://remoteok.com/remote-marketing-jobs.rss",
]

# Keywords to trigger AI analysis (to avoid sending every single RSS item to the LLM)
FILTER_KEYWORDS = [
    'compliance', 'governance', 'hallucination', 'reliability', 'eu ai act', 'hiring'
]

def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        import sys
        encoding = sys.stdout.encoding or 'cp1252'
        print(text.encode(encoding, errors='replace').decode(encoding))

def parse_rss_feeds():
    """Parses standard RSS feeds and analyzes entries."""
    safe_print(f"Scanning {len(RSS_FEEDS)} RSS feeds for market signals...")
    
    for feed_url in RSS_FEEDS:
        safe_print(f"Fetching {feed_url}...")
        feed = feedparser.parse(feed_url)
        
        # We will just process the top 10 most recent entries per feed
        for entry in feed.entries[:10]:
            title = entry.get('title', '')
            summary = entry.get('summary', '')
            link = entry.get('link', '')
            
            content_text = f"Title: {title}\nSummary: {summary}"
            
            # Simple keyword filter before burning LLM credits
            if not any(kw.lower() in content_text.lower() for kw in FILTER_KEYWORDS):
                continue
                
            safe_print("\n" + "="*60)
            safe_print(f"POTENTIAL RSS MATCH DETECTED from {feed_url}")
            safe_print(f"Title: {title}")
            safe_print("Running LLM Intent Analysis...")
            
            # 1. Analyze Intent
            score = analyze_post_intent(content_text)
            safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
            safe_print(f"Reasoning: {score.analysis_reasoning}")
            
            # 2. Save to Database
            save_lead_signal({
                "platform": "RSS",
                "source_url": link,
                "author": entry.get('author', 'unknown_rss_author'),
                "raw_content": content_text,
                "pain_score": score.pain_score,
                "intent_score": score.intent_score,
                "relevance_score": score.relevance_score,
                "total_score": score.total_score,
                "is_high_intent": score.is_high_intent,
                "suggested_pitch": score.suggested_pitch,
                "analysis_reasoning": score.analysis_reasoning
            })
            
            # 3. Trigger Notification
            if score.is_high_intent:
                safe_print("--> HIGH INTENT LEAD! Triggering n8n webhook...")
                send_n8n_webhook({
                    "source": "RSS",
                    "feed": feed.feed.get('title', feed_url),
                    "title": title,
                    "url": link,
                    "score": score.total_score,
                    "reasoning": score.analysis_reasoning,
                    "outreach_angle": score.suggested_pitch
                })
            
            time.sleep(1) # Prevent LLM rate limits

def run_rss_listener():
    init_db()
    
    # Can wrap in schedule or while loop
    parse_rss_feeds()
    safe_print("\nRSS feed scan complete.")

if __name__ == "__main__":
    safe_print("initializing Autoflow RSS Intelligence Tracker")
    run_rss_listener()
