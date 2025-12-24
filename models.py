from typing import List, Dict, Optional
from pydantic import BaseModel


class Market(BaseModel):
    tam: Optional[int] = None
    sam: Optional[int] = None
    som: Optional[int] = None
    notes: str = ""


class TeamMember(BaseModel):
    name: str = ""
    role: str = ""
    bio: str = ""


class Ask(BaseModel):
    amount: Optional[int] = None
    valuation: Optional[int] = None
    round: str = ""


class Citation(BaseModel):
    field: str
    slide: int
    quote: str


class Extraction(BaseModel):
    company_name: str = ""
    industry: str = ""
    problem: str = ""
    solution: str = ""
    market: Market = Market()
    product_usp: str = ""
    traction: str = ""
    competitors: List[str] = []
    financials: Dict[str, str] = {}
    gtm: str = ""
    team: List[TeamMember] = []
    ask: Ask = Ask()
    citations: List[Citation] = []
    missing_fields: List[str] = []


class Subscores(BaseModel):
    thesis_fit: int
    team: int
    market: int
    traction: int
    product_usp: int
    competition_dynamics: int
    go_to_market: int


class Scoring(BaseModel):
    overall_score: int
    subscores: Subscores
    rationale: str
    risks: List[str]
    confidence: float


class AnalyzeRequest(BaseModel):
    deck_text: str


class AnalyzeResponse(BaseModel):
    extraction: Extraction
    scoring: Scoring
