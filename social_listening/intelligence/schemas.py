from pydantic import BaseModel, Field

class LeadScore(BaseModel):
    pain_score: int = Field(..., description="0-40 score based on expressed pain.")
    intent_score: int = Field(..., description="0-40 score based on buying intent.")
    relevance_score: int = Field(..., description="0-20 score based on ICP fit.")
    total_score: int = Field(..., description="Sum of the three scores (max 100).")
    is_high_intent: bool = Field(..., description="True if total_score >= 75.")
    suggested_pitch: str = Field(..., description="A customized angle to reply with or DM.")
    analysis_reasoning: str = Field(..., description="Why this score was given.")
