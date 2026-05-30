import os
import sys
import requests
from dotenv import load_dotenv

# Add root directory to python path so it can find the pipeline modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import our new pipeline modules
from intelligence.scorer import analyze_post_intent
from output.database import init_db, save_lead_signal
from output.n8n_sender import send_n8n_webhook

load_dotenv()

def fetch_latest_hn_stories(limit=30):
    """This fetches the IDs of the newest stories on hacker news."""
    url = "https://hacker-news.firebaseio.com/v0/newstories.json"
    try:
        response = requests.get(url, timeout =10)
        if response.status_code == 200:
            return response.json()[:limit]
        print(f"Failed to fetch Hacker News Stories. Status: {response.status_code}")
        return []
    except Exception as e:
        print(f"Error Calling HN API: {e}")
        return []

def get_item_details(item_id):
    """Retrieves detailed text and title for a specific HN Item ID."""
    url = f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json"
    try:
        response = requests.get(url, timeout =10)
        if response.status_code == 200:
            return response.json()
        return None
    except Exception as e:
        return None

def contains_pain_signals(text):
    """ Scans text against core pain points"""
    target_keywords = [
        "hallucination", 'compliance', 'ai governance', 'show hn', 'github', 'llm production', 'prompt injection', 'rag pipeline', 'cold email', 'lead gen', 'outreach', 'sdr alternative', 'vector db', 'reliability'
    ]
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in target_keywords)

def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        import sys
        encoding = sys.stdout.encoding or 'cp1252'
        print(text.encode(encoding, errors='replace').decode(encoding))

def run_hn_listener():
    """ Main execution loop for parsing and isolating high value signals"""
    safe_print("initializing Autoflow HN Intelligence Tracker")
    
    # Initialize the database table
    init_db()
    
    story_ids = fetch_latest_hn_stories()

    if not story_ids:
        safe_print("No stories retrieved.")
        return

    safe_print(f"Scanning {len(story_ids)} recent items for enterprise pain signals... \n")

    for item_id in story_ids:
        item = get_item_details(item_id)
        if not item or item.get('type') != 'story':
            continue

        title = item.get("title", "")
        body_text = item.get('text', '')
        author = item.get('by', 'unknown')
        full_content = f"{title}\n{body_text}"
        post_url = f"https://news.ycombinator.com/item?id={item_id}"

        # 1. Simple Keyword Filtering
        if contains_pain_signals(full_content):
            safe_print("=" * 60)
            safe_print(f"POTENTIAL KEYWORD MATCH DETECTED")
            safe_print(f"Title: {title}")
            safe_print(f"Link: {post_url}")
            
            # 2. AI Lead Scoring
            safe_print("Running LLM Intent Analysis...")
            score = analyze_post_intent(full_content)
            safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
            safe_print(f"Reasoning: {score.analysis_reasoning}")
            
            # 3. Save to Database
            signal_data = {
                "platform": "HackerNews",
                "source_url": post_url,
                "author": author,
                "raw_content": full_content,
                "pain_score": score.pain_score,
                "intent_score": score.intent_score,
                "relevance_score": score.relevance_score,
                "total_score": score.total_score,
                "is_high_intent": score.is_high_intent,
                "suggested_pitch": score.suggested_pitch,
                "analysis_reasoning": score.analysis_reasoning,
            }
            save_lead_signal(signal_data)
            
            # 4. Trigger Webhook if High Intent
            if score.is_high_intent:
                send_n8n_webhook(signal_data)
                
            safe_print("=" * 60 + "\n")

if __name__ == "__main__":
    run_hn_listener()
