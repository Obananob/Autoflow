import os
import sys
from datetime import datetime, timedelta
import time
from dotenv import load_dotenv
from github import Github, GithubException

# Ensure project root is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from intelligence.scorer import analyze_post_intent
from output.database import save_lead_signal, init_db
from output.n8n_sender import send_n8n_webhook

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Initialize GitHub client
if GITHUB_TOKEN:
    g = Github(GITHUB_TOKEN)
else:
    print("Warning: GITHUB_TOKEN not found in .env. Using unauthenticated client (strict rate limits).")
    g = Github()

# B2B pain point keywords we are looking for in engineering teams
TARGET_KEYWORDS = [
    '"hallucination"',
    '"prompt injection"',
    '"rag pipeline"',
    '"llm production"',
    '"vector db"',
    '"openai rate limit"'
]

def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        import sys
        encoding = sys.stdout.encoding or 'cp1252'
        print(text.encode(encoding, errors='replace').decode(encoding))

def search_github_issues():
    """Searches recent GitHub issues for target keywords."""
    safe_print(f"Scanning recent GitHub issues for enterprise AI pain signals...")
    
    # We look for issues created in the last 2 days
    two_days_ago = (datetime.utcnow() - timedelta(days=2)).strftime('%Y-%m-%d')
    
    for keyword in TARGET_KEYWORDS:
        query = f'{keyword} state:open type:issue created:>={two_days_ago}'
        try:
            issues = g.search_issues(query=query, sort='created', order='desc')
            
            # We'll just look at the first 5 recent issues per keyword to avoid rate limits
            count = 0
            for issue in issues:
                if count >= 5:
                    break
                    
                # Skip issues that don't have a body
                if not issue.body:
                    continue
                    
                content_text = f"Title: {issue.title}\nBody: {issue.body[:1000]}" # Limit body length
                
                safe_print("\n" + "="*60)
                safe_print("POTENTIAL GITHUB PAIN SIGNAL DETECTED")
                safe_print(f"Repo: {issue.repository.full_name}")
                safe_print(f"Title: {issue.title}")
                safe_print(f"URL: {issue.html_url}")
                safe_print("Running LLM Intent Analysis...")
                
                # 1. Analyze Intent
                score = analyze_post_intent(content_text)
                safe_print(f"Score: {score.total_score}/100 (High Intent: {score.is_high_intent})")
                safe_print(f"Reasoning: {score.analysis_reasoning}")
                
                # 2. Save to Database
                save_lead_signal({
                    "platform": "GitHub",
                    "source_url": issue.html_url,
                    "author": issue.user.login,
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
                    print("--> HIGH INTENT LEAD! Triggering n8n webhook...")
                    send_n8n_webhook({
                        "source": "GitHub",
                        "repo": issue.repository.full_name,
                        "title": issue.title,
                        "url": issue.html_url,
                        "author": issue.user.login,
                        "score": score.total_score,
                        "reasoning": score.analysis_reasoning,
                        "outreach_angle": score.suggested_pitch
                    })
                
                count += 1
                time.sleep(2) # Respect rate limits
                
        except GithubException as e:
            print(f"GitHub API Error for keyword '{keyword}': {e}")
            if e.status == 403:
                 print("Rate limit likely hit. Pausing for 60 seconds...")
                 time.sleep(60)

def run_github_listener():
    init_db()
    
    # Run once and exit (could be wrapped in a while True loop for continuous monitoring)
    search_github_issues()
    print("\nGitHub stream scan complete.")

if __name__ == "__main__":
    print("initializing Autoflow GitHub Intelligence Tracker")
    run_github_listener()
