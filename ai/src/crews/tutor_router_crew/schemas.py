from typing import Literal

from pydantic import BaseModel, Field


class TutorRouterDecision(BaseModel):
    intent: Literal["translation", "vocabulary", "off_topic"] = Field(
        description="Detected user intent."
    )
    normalized_query: str = Field(
        description="Normalized query text for specialist handling."
    )
    assistant_response: str = Field(
        description="Direct response when intent is off_topic."
    )
    reasoning: str = Field(
        default="",
        description="Short rationale for routing decision.",
    )
