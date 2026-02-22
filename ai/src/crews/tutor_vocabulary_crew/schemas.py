from pydantic import BaseModel, Field


class TutorVocabularyResponse(BaseModel):
    word: str = Field(default="", description="Suggested target-language word.")
    translation: str = Field(default="", description="Meaning in learner's native language.")
    example_sentence: str = Field(default="", description="Short example sentence in target language.")
    response_text: str = Field(description="Human-friendly chat response.")
