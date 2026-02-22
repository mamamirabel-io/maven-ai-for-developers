import os
from typing import Optional, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field
from supabase import Client, create_client


class SaveWordPairToolSchema(BaseModel):
    source_word: str = Field(..., description="The word in the user's native language")
    translated_word: str = Field(..., description="The translation in the target language")
    context_sentence: Optional[str] = Field(
        default=None,
        description="Optional example sentence using the translated word",
    )


class SaveWordPairTool(BaseTool):
    name: str = "save_word_pair"
    description: str = (
        "Save a source/translation word pair to the user's personal flashcard deck. "
        "Use this when user explicitly asks to save a word or confirms 'save it'."
    )
    args_schema: Type[BaseModel] = SaveWordPairToolSchema

    user_id: str = Field(default="")
    user_token: str = Field(default="")
    supabase_url: str = Field(default_factory=lambda: os.getenv("SUPABASE_URL", ""))
    supabase_anon_key: str = Field(default_factory=lambda: os.getenv("SUPABASE_ANON_KEY", ""))

    @staticmethod
    def _normalize_for_match(value: str) -> str:
        return " ".join(value.strip().split()).casefold()

    def _run(self, source_word: str, translated_word: str, context_sentence: Optional[str] = None) -> str:
        if not self.user_id or not self.user_token:
            return "I couldn't save this yet because your session is missing. Please try again."

        if not self.supabase_url or not self.supabase_anon_key:
            return "I couldn't save this due to missing database configuration."

        normalized_source = source_word.strip()
        normalized_translated = translated_word.strip()
        normalized_context = context_sentence.strip() if context_sentence else None
        normalized_source_key = self._normalize_for_match(normalized_source)
        normalized_translated_key = self._normalize_for_match(normalized_translated)

        if not normalized_source or not normalized_translated:
            return "I need both the source word and translated word to save this pair."

        try:
            user_supabase: Client = create_client(self.supabase_url, self.supabase_anon_key)
            user_supabase.postgrest.auth(self.user_token)

            existing = (
                user_supabase
                .table("word_pairs")
                .select("source_word,translated_word")
                .eq("user_id", self.user_id)
                .execute()
            )

            if existing.data and any(
                (
                    self._normalize_for_match(str(pair.get("source_word", ""))) == normalized_source_key
                    and self._normalize_for_match(str(pair.get("translated_word", ""))) == normalized_translated_key
                )
                or (
                    self._normalize_for_match(str(pair.get("source_word", ""))) == normalized_translated_key
                    and self._normalize_for_match(str(pair.get("translated_word", ""))) == normalized_source_key
                )
                for pair in existing.data
            ):
                return (
                    f"This pair is already in your flashcard deck: "
                    f"'{normalized_source} → {normalized_translated}'."
                )

            payload = {
                "user_id": self.user_id,
                "source_word": normalized_source,
                "translated_word": normalized_translated,
            }
            if normalized_context:
                payload["context_sentence"] = normalized_context

            try:
                user_supabase.table("word_pairs").insert(payload).execute()
            except Exception as insert_error:
                insert_message = str(insert_error).lower()
                if "duplicate" in insert_message or "unique" in insert_message:
                    return (
                        f"This pair is already in your flashcard deck: "
                        f"'{normalized_source} → {normalized_translated}'."
                    )
                raise

            inserted_check = (
                user_supabase
                .table("word_pairs")
                .select("id")
                .eq("user_id", self.user_id)
                .eq("source_word", normalized_source)
                .eq("translated_word", normalized_translated)
                .limit(1)
                .execute()
            )

            if not (inserted_check.data and len(inserted_check.data) > 0):
                return "I couldn't save the word pair right now. Please try again in a moment."

            # Keep compatibility with existing flashcards feature backed by public.words
            existing_word = (
                user_supabase
                .table("words")
                .select("word,translation")
                .execute()
            )

            word_exists = bool(existing_word.data) and any(
                (
                    self._normalize_for_match(str(word.get("word", ""))) == normalized_source_key
                    and self._normalize_for_match(str(word.get("translation", ""))) == normalized_translated_key
                )
                or (
                    self._normalize_for_match(str(word.get("word", ""))) == normalized_translated_key
                    and self._normalize_for_match(str(word.get("translation", ""))) == normalized_source_key
                )
                for word in existing_word.data
            )

            if not word_exists:
                user_supabase.table("words").insert(
                    {
                        "word": normalized_source,
                        "translation": normalized_translated,
                    }
                ).execute()

            return (
                f"Done! I've saved '{normalized_source} → {normalized_translated}' "
                "to your flashcard deck."
            )
        except Exception:
            return "I couldn't save the word pair right now. Please try again in a moment."