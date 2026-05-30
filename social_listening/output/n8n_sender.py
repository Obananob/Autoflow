import os
import requests
from dotenv import load_dotenv

load_dotenv()

# Support both N8N_WEBHOOK_URL and N8N_WENHOOK_URL env vars
N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", os.getenv("N8N_WENHOOK_URL"))

def send_n8n_webhook(lead_data: dict):
    """Send lead data to n8n alert webhook."""
    if not N8N_WEBHOOK_URL:
        print("Warning: N8N_WEBHOOK_URL not configured. Webhook alert skipped.")
        return False

    try:
        response = requests.post(N8N_WEBHOOK_URL, json=lead_data, timeout=10)
        if response.status_code in [200, 201]:
            print("Successfully fired n8n webhook notification!")
            return True
        else:
            print(f"Failed to fire n8n webhook. Status code: {response.status_code}")
            return False
    except Exception as e:
        print(f"Error sending n8n webhook: {e}")
        return False
