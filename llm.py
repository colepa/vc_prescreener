import os
import json
from typing import Dict

from dotenv import load_dotenv

import requests

from models import Extraction, Scoring, AnalyzeResponse
from prompts import build_extraction_prompt, build_scoring_prompt
from scorecard import compute_overall_from_subscores


load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY environment variable is not set")

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4.1-mini")  # adjust if needed


def _call_openai_json(prompt: str) -> Dict:
    """
    Helper: calls OpenAI Chat Completions API and expects a JSON object response.
    """
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    data = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": "You are a careful AI that ONLY returns valid JSON."},
            {"role": "user", "content": prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
    }

    resp = requests.post(OPENAI_API_URL, headers=headers, json=data, timeout=60)
    resp.raise_for_status()
    raw = resp.json()

    content = raw["choices"][0]["message"]["content"]
    return json.loads(content)


async def analyze_deck(deck_text: str) -> AnalyzeResponse:
    # 1) Extraction
    extraction_prompt = build_extraction_prompt(deck_text)
    extraction_json = _call_openai_json(extraction_prompt)
    extraction = Extraction(**extraction_json)

    # 2) Scoring
    scoring_prompt = build_scoring_prompt(extraction)
    scoring_json = _call_openai_json(scoring_prompt)
    scoring = Scoring(**scoring_json)
    
    # 3) Override overall_score using Excel scorecard weights
    overall = compute_overall_from_subscores(scoring.subscores)
    scoring.overall_score = overall

    return AnalyzeResponse(extraction=extraction, scoring=scoring)
