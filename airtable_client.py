import os
import requests
from typing import Dict, Any, List

from models import AnalyzeResponse, TeamMember


AIRTABLE_BASE_ID = os.getenv("AIRTABLE_BASE_ID")
AIRTABLE_DEALS_TABLE = os.getenv("AIRTABLE_DEALS_TABLE", "Deals")
AIRTABLE_PAT = os.getenv("AIRTABLE_PAT")

if not AIRTABLE_BASE_ID:
    raise RuntimeError("AIRTABLE_BASE_ID is not set")
if not AIRTABLE_PAT:
    raise RuntimeError("AIRTABLE_PAT is not set")

# Standard Airtable Web API endpoint (v0-style)
AIRTABLE_API_URL = f"https://api.airtable.com/v0/{AIRTABLE_BASE_ID}/{AIRTABLE_DEALS_TABLE}"


def _build_team_summary(team_members: List[TeamMember]) -> str:
    """
    Convert structured team into a human-readable summary for a single long text field.
    """
    if not team_members:
        return ""

    lines = []
    for member in team_members:
        # member is a TeamMember Pydantic model
        name = member.name or ""
        role = member.role or ""
        bio = member.bio or ""

        parts = [p for p in [name, f"({role})" if role else "", bio] if p]
        if parts:
            lines.append(" ".join(parts))

    return "\n".join(lines)



def _build_financials_text(financials: Dict[str, str]) -> str:
    if not financials:
        return ""
    lines = []
    for key, value in financials.items():
        if value:
            lines.append(f"{key}: {value}")
    return "\n".join(lines)


def build_deal_fields(result: AnalyzeResponse, metadata: Dict[str, str]) -> Dict[str, Any]:
    """
    Map AnalyzeResponse + email metadata into Airtable record fields.
    """
    ext = result.extraction
    sc = result.scoring

    team_summary = _build_team_summary(ext.team)
    financials_text = _build_financials_text(ext.financials)

    # Metadata: from Gmail worker (source email, subject, ids, filename)
    source_email = metadata.get("source_email", "")
    source_name = metadata.get("source_name", "")
    email_subject = metadata.get("email_subject", "")
    message_id = metadata.get("message_id", "")
    filename = metadata.get("filename", "")

    fields: Dict[str, Any] = {
        # Core company info
        "Company Name": ext.company_name or "(Unknown company)",
        "Industry": ext.industry,
        "Problem": ext.problem,
        "Solution": ext.solution,
        # numeric, for sorting
        "TAM": ext.market.tam,    
        "SAM": ext.market.sam,
        "SOM": ext.market.som,
        # text, for context
        "Market Notes": ext.market.notes if ext.market else "",
        "Product USP": ext.product_usp,
        "Traction": ext.traction,
        "Competitors": ", ".join(ext.competitors) if ext.competitors else "",
        "Financials": financials_text,
        "GTM Strategy": ext.gtm,
        "Team Summary": team_summary,
        "Ask Amount": ext.ask.amount,
        "Ask Valuation": ext.ask.valuation,
        "Ask Round": ext.ask.round if ext.ask else "",

        # Source metadata
        "Source Email": source_email,
        "Source Name": source_name,
        "Email Subject": email_subject,
        "Gmail Message ID": message_id,
        "Deck Filename": filename,

        # Scores
        "Overall Score": sc.overall_score,
        "Thesis Fit": sc.subscores.thesis_fit,
        "Team Score": sc.subscores.team,
        "Market Score": sc.subscores.market,
        "Traction Score": sc.subscores.traction,
        "USP Score": sc.subscores.product_usp,
        "Competition Score": sc.subscores.competition_dynamics,
        "GTM Score": sc.subscores.go_to_market,
        "Confidence": sc.confidence,
    }

    return fields


def create_deal_record(result: AnalyzeResponse, metadata: Dict[str, str]) -> Dict[str, Any]:
    """
    Create a single Airtable record for a scored deal.

    Returns the Airtable API response (parsed JSON).
    """
    fields = build_deal_fields(result, metadata)

    headers = {
        "Authorization": f"Bearer {AIRTABLE_PAT}",
        "Content-Type": "application/json",
    }

    payload = {
        "records": [
            {
                "fields": fields
            }
        ]
    }

    resp = requests.post(AIRTABLE_API_URL, json=payload, headers=headers, timeout=30)
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        # Print response body for easier debugging
        print("Error from Airtable:", resp.text)
        raise e

    data = resp.json()
    # You can inspect this to confirm record id, createdTime, etc.
    return data
