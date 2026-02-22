from pydantic import BaseModel, Field


class TutorTextResponse(BaseModel):
    response_text: str = Field(description="Assistant response text to show in chat.")
