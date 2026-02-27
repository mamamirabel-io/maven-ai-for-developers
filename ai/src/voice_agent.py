import logging
import os
import re
import unicodedata
from difflib import SequenceMatcher
from dataclasses import dataclass
from textwrap import dedent

from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobExecutorType,
    JobRequest,
    WorkerOptions,
    cli,
    inference,
)
from livekit.agents.llm import ChatContext, ChatMessage, StopResponse
from supabase import Client, create_client
from lib.tracer import tracer

load_dotenv(".env")

logger = logging.getLogger("wordpan-voice-agent")

TURKISH_CHAR_MAP = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "İ": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
    }
)


@dataclass(frozen=True)
class WordPair:
    english: str
    translations: list[str]


def normalize_text(value: str) -> str:
    lowered = value.strip().lower().translate(TURKISH_CHAR_MAP)
    without_accents = "".join(
        char for char in unicodedata.normalize("NFD", lowered) if unicodedata.category(char) != "Mn"
    )
    return re.sub(r"[^a-z0-9\s]", "", without_accents).strip()


class WordGameEngine:
    def __init__(self, words: list[WordPair]) -> None:
        if not words:
            raise ValueError("Word list cannot be empty")
        self._words = words
        self._index = 0

    def current_pair(self) -> WordPair:
        return self._words[self._index]

    def advance(self) -> WordPair:
        self._index = (self._index + 1) % len(self._words)
        return self.current_pair()

    def is_correct_answer(self, answer: str, pair: WordPair) -> bool:
        normalized_answer = normalize_text(answer)
        if not normalized_answer:
            return False

        normalized_translations = {normalize_text(item) for item in pair.translations if normalize_text(item)}
        answer_tokens = [token for token in normalized_answer.split() if token]

        if normalized_answer in normalized_translations:
            return True

        for translation in normalized_translations:
            if translation in answer_tokens:
                return True

            if translation in normalized_answer and len(translation) >= 3:
                return True

            similarity_full = SequenceMatcher(None, normalized_answer, translation).ratio()
            if similarity_full >= 0.8:
                return True

            if any(SequenceMatcher(None, token, translation).ratio() >= 0.84 for token in answer_tokens):
                return True

        return False


FALLBACK_WORD_LIST = [
    WordPair(english="cat", translations=["kedi"]),
    WordPair(english="dog", translations=["kopek", "köpek"]),
    WordPair(english="house", translations=["ev"]),
    WordPair(english="water", translations=["su"]),
    WordPair(english="book", translations=["kitap"]),
    WordPair(english="food", translations=["yemek"]),
]


def load_word_pairs_from_supabase() -> list[WordPair]:
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_anon_key = os.getenv("SUPABASE_ANON_KEY", "")

    if not supabase_url or not supabase_anon_key:
        logger.warning("SUPABASE_URL or SUPABASE_ANON_KEY is missing. Using fallback word list.")
        return FALLBACK_WORD_LIST

    try:
        client: Client = create_client(supabase_url, supabase_anon_key)
        response = client.table("words").select("word, translation").execute()

        rows = response.data or []
        pairs: list[WordPair] = []
        for row in rows:
            english_word = str(row.get("word", "")).strip()
            translation = str(row.get("translation", "")).strip()

            if not english_word or not translation:
                continue

            pairs.append(WordPair(english=english_word, translations=[translation]))

        if not pairs:
            logger.warning("No valid rows found in public.words. Using fallback word list.")
            return FALLBACK_WORD_LIST

        logger.info("Loaded %s word pairs from Supabase", len(pairs))
        return pairs
    except Exception as error:
        logger.exception("Failed to load word pairs from Supabase: %s", error)
        return FALLBACK_WORD_LIST


class WordGameAgent(Agent):
    def __init__(self, target_language: str = "Turkish", words: list[WordPair] | None = None) -> None:
        instructions = dedent(
            """
            You are WordPan, a friendly language-learning voice game host.
            Keep every response concise and natural for speech.
            Never use markdown, emojis, or bullet points.
            After each answer, provide feedback and ask the next word unless the player asked to stop.
            """
        )
        super().__init__(instructions=instructions)
        self.target_language = target_language
        self.game = WordGameEngine(words or FALLBACK_WORD_LIST)
        self.is_stopped = False

    def opening_prompt(self) -> str:
        current = self.game.current_pair()
        return dedent(
            f"""
            Start the voice vocabulary game now.
            Greet the player and ask this first question:
            How do you say '{current.english}' in {self.target_language}?
            Tell the player they can say 'stop game' anytime to finish.
            """
        ).strip()

    async def on_user_turn_completed(self, turn_ctx: ChatContext, new_message: ChatMessage) -> None:
        if self.is_stopped:
            raise StopResponse()

        with tracer.start_as_current_span("voice_agent.user_turn") as span:
            player_answer = (new_message.text_content or "").strip()
            if not player_answer:
                span.set_attribute("wordpan.user_turn.empty", True)
                raise StopResponse()

            if normalize_text(player_answer) in {"stop", "stop game", "quit", "exit", "end game"}:
                self.is_stopped = True
                span.set_attribute("wordpan.game.stopped", True)
                new_message.content = (
                    "The player asked to stop the game. Give a short friendly goodbye and do not ask another question."
                )
                return

            current = self.game.current_pair()
            correct = self.game.is_correct_answer(player_answer, current)
            next_pair = self.game.advance()
            accepted = ", ".join(current.translations)

            span.set_attribute("wordpan.current_word", current.english)
            span.set_attribute("wordpan.answer_correct", correct)
            span.set_attribute("wordpan.next_word", next_pair.english)

            new_message.content = dedent(
                f"""
                Evaluate the player's answer for a translation game.

                target_language: {self.target_language}
                english_word: {current.english}
                accepted_translations: {accepted}
                player_answer: {player_answer}
                answer_is_correct: {str(correct).lower()}
                next_english_word: {next_pair.english}

                Rules for your spoken response:
                1) If answer_is_correct is true: confirm success and repeat one accepted translation.
                2) If false: say it is incorrect and provide the correct translation.
                3) Then ask: How do you say '{next_pair.english}' in {self.target_language}?
                4) Keep total response to two short sentences.
                """
            ).strip()


async def entrypoint(ctx: JobContext) -> None:
    with tracer.start_as_current_span("voice_agent.entrypoint") as span:
        span.set_attribute("wordpan.room_name", ctx.room.name)
    ctx.log_context_fields = {"room": ctx.room.name}

    session = AgentSession(
        stt=inference.STT(
            model=os.getenv("LIVEKIT_STT", "deepgram/nova-3"),
            language=os.getenv("LIVEKIT_STT_LANGUAGE", "tr"),
        ),
        llm=os.getenv("LIVEKIT_LLM", "openai/gpt-4.1-mini"),
        tts=inference.TTS(
            model=os.getenv("LIVEKIT_TTS_MODEL", "cartesia/sonic-2"),
            voice=os.getenv("LIVEKIT_TTS_VOICE", "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"),
            language=os.getenv("TARGET_LANGUAGE_CODE", "tr"),
        ),
        turn_detection="stt",
    )

    await ctx.connect()

    words = load_word_pairs_from_supabase()
    with tracer.start_as_current_span("voice_agent.word_list_loaded") as span:
        span.set_attribute("wordpan.word_count", len(words))

    assistant = WordGameAgent(
        target_language=os.getenv("TARGET_LANGUAGE_NAME", "Turkish"),
        words=words,
    )
    await session.start(agent=assistant, room=ctx.room)
    session.generate_reply(user_input=assistant.opening_prompt())


async def handle_request(request: JobRequest) -> None:
    await request.accept(identity="wordpan-voice-agent")


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            request_fnc=handle_request,
            job_executor_type=JobExecutorType.THREAD,
            num_idle_processes=0,
            initialize_process_timeout=30.0,
        )
    )
