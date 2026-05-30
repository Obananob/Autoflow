import os
import json
from openai import OpenAI
from dotenv import load_dotenv
from .schemas import LeadScore

load_dotenv()

# We support either OpenRouter or standard OpenAI
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if OPENAI_API_KEY:
    client = OpenAI(api_key=OPENAI_API_KEY)
    MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
elif OPENROUTER_API_KEY:
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=OPENROUTER_API_KEY,
    )
    # Using the dynamic 'openrouter/free' model which automatically routes to an available free model
    MODEL = os.getenv("LLM_MODEL", "openrouter/free")  
else:
    client = None
    MODEL = None

SYSTEM_PROMPT = """
You are Autoflow's elite Lead Scoring Intelligence Agent. 
Your job is to read social media posts and score them strictly on a scale from 0 to 100 based on how likely they are to buy our solution.

Autoflow solves:
- B2B Lead Generation and Outreach automation
- SDR alternatives / automated cold email
- AI reliability / hallucination prevention in enterprise AI

Score the lead based on:
1. Pain Level (0-40): Are they actively complaining about a problem we solve? (e.g. "My SDRs are failing", "Cold email is dead", "LLMs hallucinate too much").
2. Intent Level (0-40): Are they looking to buy or find a solution right now? (e.g. "What tool does X?", "Looking for recommendations").
3. Relevance Level (0-20): Are they B2B / SaaS / Enterprise?

If the total score >= 75, set is_high_intent to true.
Always write a short, highly customized outreach pitch angle we can use to reply to them or DM them.
"""

def analyze_post_intent(content: str) -> LeadScore:
    """Analyzes a social post and returns a structured LeadScore."""
    if client is None:
        print("Warning: No LLM API Key found. Returning mock zero score.")
        return LeadScore(
            pain_score=0, intent_score=0, relevance_score=0, 
            total_score=0, is_high_intent=False, 
            suggested_pitch="", analysis_reasoning="No API key configured."
        )

    try:
        response = client.beta.chat.completions.parse(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Please score this post:\n\n{content}"}
            ],
            response_format=LeadScore,
        )
        return response.choices[0].message.parsed
    except Exception as e:
        print(f"Error during LLM scoring: {e}")
        # Return a safe fallback on error
        return LeadScore(
            pain_score=0, intent_score=0, relevance_score=0, 
            total_score=0, is_high_intent=False, 
            suggested_pitch="", analysis_reasoning=f"Error: {str(e)}"
        )
