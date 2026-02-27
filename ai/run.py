import asyncio
import datetime
import os
import uuid
import re
import warnings
import traceback
from functools import wraps
from typing import Optional

from flask import Flask, request, jsonify
from flask_cors import CORS
from openinference.instrumentation import using_session
from openinference.semconv.trace import SpanAttributes
from supabase import create_client, Client
from livekit import api as livekit_api

from crews.random_phrase_crew.crew import RandomPhraseCrew
from crews.random_phrase_crew.schemas import PhraseOutput
from crews.tutor_router_crew.crew import TutorRouterCrew
from crews.tutor_router_crew.schemas import TutorRouterDecision
from crews.tutor_translation_crew.crew import TutorTranslationCrew
from crews.tutor_translation_crew.schemas import TutorTextResponse
from crews.tutor_vocabulary_crew.crew import TutorVocabularyCrew
from crews.tutor_vocabulary_crew.schemas import TutorVocabularyResponse
from crews.translation_crew.crew import TranslationCrew
from crews.translation_crew.schemas import TranslationOutput
from crews.tools.save_word_pair_tool import SaveWordPairTool

from lib.tracer import traceable, tracer

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")

# Initialize Flask app
app = Flask(__name__)

# Configure CORS - allow requests from localhost frontend
CORS(app, resources={
    r"/api/*": {
        "origins": [
            "http://localhost:5173",  # Vite dev server
            "http://localhost:3000",  # Alternative port
            "http://127.0.0.1:5173",
            "http://127.0.0.1:3000"
        ],
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"],
        "supports_credentials": True
    }
})

# Initialize Supabase client
SUPABASE_URL = os.getenv("SUPABASE_URL", "http://127.0.0.1:54321")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
AI_REQUEST_TIMEOUT_SECONDS = int(os.getenv("AI_REQUEST_TIMEOUT_SECONDS", "45"))


def is_rate_limit_error(error: Exception) -> bool:
    """Detect provider rate-limit errors from exception metadata/text."""
    status_code = getattr(error, "status_code", None)
    if status_code == 429:
        return True

    error_text = str(error).lower()
    rate_limit_markers = [
        "rate limit",
        "too many requests",
        "429",
        "quota exceeded",
    ]
    return any(marker in error_text for marker in rate_limit_markers)


def build_error_response(error: Exception) -> tuple[dict, int]:
    """Build consistent, user-friendly API error payloads."""
    if isinstance(error, asyncio.TimeoutError):
        return {
            "code": "TIMEOUT",
            "error": "The AI service is taking longer than expected. Please try again.",
        }, 504

    if is_rate_limit_error(error):
        return {
            "code": "RATE_LIMITED",
            "error": "Too many requests right now. Please wait a moment and try again.",
        }, 429

    return {
        "code": "AI_SERVICE_ERROR",
        "error": "Something went wrong while contacting the AI service. Please try again.",
    }, 500


def log_api_error(endpoint: str, error: Exception) -> None:
    print(f"\n=== ERROR in {endpoint} ===")
    print(f"Error: {str(error)}")
    print(traceback.format_exc())
    print("=== END ERROR ===")


async def kickoff_with_timeout(coroutine):
    """Run a CrewAI coroutine with global timeout protection."""
    return await asyncio.wait_for(coroutine, timeout=AI_REQUEST_TIMEOUT_SECONDS)


def require_auth(f):
    """
    Decorator to require authentication for endpoints.
    Validates the JWT token from the Authorization header.
    """
    @wraps(f)
    async def decorated_function(*args, **kwargs):
        auth_header = request.headers.get("Authorization")

        if not auth_header:
            return jsonify({"error": "Authorization header is required"}), 401

        # Extract token from "Bearer <token>" format
        try:
            token = auth_header.split(" ")[1] if " " in auth_header else auth_header
        except IndexError:
            return jsonify({"error": "Invalid authorization header format"}), 401

        try:
            # Verify the JWT token with Supabase
            user_response = supabase.auth.get_user(token)
            request.user = user_response.user
        except Exception as e:
            return jsonify({"error": f"Authentication failed: {str(e)}"}), 401

        return await f(*args, **kwargs)

    return decorated_function


async def get_user_context(user_id: str, user_token: str) -> Optional[str]:
    """Fetch user context from Supabase."""
    try:
        user_supabase: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
        user_supabase.postgrest.auth(user_token)
        
        response = user_supabase.table("profiles").select("context").eq("id", user_id).execute()

        if response.data and len(response.data) > 0:
            return response.data[0].get("context", "")
        return None
    except Exception as e:
        print(f"Error fetching user context: {e}")
        return None


async def get_user_profile(user_id: str, user_token: str) -> Optional[dict]:
    """Fetch user profile including language preferences from Supabase."""
    try:
        user_supabase: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)
        user_supabase.postgrest.auth(user_token)
        
        response = user_supabase.table("profiles").select("*").eq("id", user_id).execute()

        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
    except Exception as e:
        print(f"Error fetching user profile: {e}")
        return None


@traceable
async def generate_random_phrase(words: list[str], user_context: str) -> PhraseOutput:
    """
    Generate a random phrase using the RandomPhraseCrew.

    Args:
        words: List of words to use in the phrase
        user_context: User context to personalize the phrase

    Returns:
        PhraseOutput with phrase and words used
    """
    inputs = {
        'words': jsonify(words).get_data(as_text=True),
        'user_context': jsonify(user_context).get_data(as_text=True)
    }

    result = await kickoff_with_timeout(
        RandomPhraseCrew().crew().kickoff_async(inputs=inputs)
    )

    # CrewAI returns a result with a .pydantic attribute containing the Pydantic model
    if hasattr(result, 'pydantic'):
        return result.pydantic

    # Fallback - return a basic PhraseOutput
    return PhraseOutput(phrase=str(result), words=words)


@traceable
async def translate_word(
    word: str, 
    source_language: str, 
    target_language: str, 
    user_context: str
) -> TranslationOutput:
    """
    Translate a word with context and examples using the TranslationCrew.

    Args:
        word: The word to translate
        source_language: Source language
        target_language: Target language
        user_context: User context to personalize the translation

    Returns:
        TranslationOutput with translations, examples, and notes
    """
    inputs = {
        'word': word,
        'source_language': source_language,
        'target_language': target_language,
        'user_context': user_context or ""
    }

    result = await kickoff_with_timeout(
        TranslationCrew().crew().kickoff_async(inputs=inputs)
    )

    # CrewAI returns a result with a .pydantic attribute containing the Pydantic model
    if hasattr(result, 'pydantic'):
        return result.pydantic

    # Fallback - return a basic TranslationOutput
    return TranslationOutput(
        word=word,
        source_language=source_language,
        target_language=target_language,
        primary_translation=str(result),
        alternative_translations=[],
        examples=[],
        notes=""
    )


def format_conversation_history(history: list[dict]) -> str:
    """Serialize conversation history to plain text for prompt context."""
    if not history:
        return ""

    lines: list[str] = []
    for message in history:
        role = str(message.get("role", "user")).strip().lower()
        content = str(message.get("content", "")).strip()
        if not content:
            continue
        speaker = "User" if role == "user" else "Assistant"
        lines.append(f"{speaker}: {content}")

    return "\n".join(lines)


def is_affirmative_response(message: str) -> bool:
    lowered = message.strip().lower()
    affirmative_markers = {
        "yes",
        "yeah",
        "yep",
        "sure",
        "ok",
        "okay",
        "please do",
        "do it",
        "sounds good",
        "absolutely",
    }
    return lowered in affirmative_markers


def assistant_recently_prompted_save(history: list[dict]) -> bool:
    if not history:
        return False

    prompt_markers = [
        "would you like to save",
        "save this word pair",
        "save this pair",
        "save it",
        "add to your flashcard",
        "add it to your",
    ]

    for message in reversed(history):
        role = str(message.get("role", "")).strip().lower()
        if role != "assistant":
            continue

        content = str(message.get("content", "")).strip().lower()
        if not content:
            continue

        return any(marker in content for marker in prompt_markers)

    return False


def is_save_request(message: str, history: Optional[list[dict]] = None) -> bool:
    lowered = message.strip().lower()
    save_markers = [
        "save",
        "add to my list",
        "add to flashcard",
        "add to deck",
        "save it",
    ]

    if any(marker in lowered for marker in save_markers):
        return True

    if is_affirmative_response(message) and assistant_recently_prompted_save(history or []):
        return True

    return False


def has_valid_vocabulary_payload(result: TutorVocabularyResponse) -> bool:
    return bool(result.word.strip()) and bool(result.translation.strip())


def has_valid_latest_vocabulary_payload(payload: dict) -> bool:
    return bool(str(payload.get("word", "")).strip()) and bool(str(payload.get("translation", "")).strip())


def extract_latest_vocabulary_from_history(history: list[dict]) -> Optional[dict]:
    """Best-effort extraction of the latest suggested pair from assistant messages."""
    if not history:
        return None

    patterns = [
        re.compile(r"word:\s*([^,.;\n]+),\s*which\s+translates\s+to\s+([^,.;\n]+)", re.IGNORECASE),
        re.compile(r"'([^']+)'\s+translates\s+to\s+'([^']+)'", re.IGNORECASE),
        re.compile(r"\b([^\s,.;:]{2,})\b\s*(?:→|->)\s*\b([^\s,.;:]{2,})\b", re.IGNORECASE),
    ]

    for message in reversed(history):
        role = str(message.get("role", "")).strip().lower()
        if role != "assistant":
            continue

        content = str(message.get("content", "")).strip()
        if not content:
            continue

        lowered = content.lower()
        if (
            "i've saved" in lowered
            or "already in your flashcard deck" in lowered
            or "saved to your flashcard deck" in lowered
        ):
            continue

        for pattern in patterns:
            match = pattern.search(content)
            if not match:
                continue

            word = (match.group(1) or "").strip()
            translation = (match.group(2) or "").strip()

            if word and translation:
                return {
                    "word": word,
                    "translation": translation,
                    "example_sentence": "",
                }

    return None


def save_latest_vocabulary_pair(
    user_id: str,
    user_token: str,
    latest_vocabulary: dict,
) -> str:
    tool = SaveWordPairTool(user_id=user_id, user_token=user_token)
    return tool.run(
        source_word=str(latest_vocabulary.get("translation", "")),
        translated_word=str(latest_vocabulary.get("word", "")),
        context_sentence=str(latest_vocabulary.get("example_sentence", "") or ""),
    )


@traceable
async def route_tutor_message(
    message: str,
    source_language: str,
    target_language: str,
    user_context: str,
    conversation_history: str,
    trace_session_id: str = "",
) -> TutorRouterDecision:
    """Run the tutor router to classify message intent."""
    inputs = {
        "message": message,
        "source_language": source_language,
        "target_language": target_language,
        "user_context": user_context or "",
        "conversation_history": conversation_history or "",
    }

    result = await kickoff_with_timeout(
        TutorRouterCrew().crew().kickoff_async(inputs=inputs)
    )
    if hasattr(result, "pydantic"):
        return result.pydantic

    text_result = str(result).lower()
    if "vocabulary" in text_result:
        intent = "vocabulary"
    elif "off_topic" in text_result or "off-topic" in text_result:
        intent = "off_topic"
    else:
        intent = "translation"

    return TutorRouterDecision(
        intent=intent,
        normalized_query=message,
        assistant_response=""
        if intent != "off_topic"
        else "I can only help with language learning topics. Ask me about translations, grammar, or vocabulary.",
        reasoning="fallback parsing",
    )


@traceable
async def handle_translation_intent(
    message: str,
    source_language: str,
    target_language: str,
    user_context: str,
    conversation_history: str,
    user_id: str,
    user_token: str,
    trace_session_id: str = "",
) -> TutorTextResponse:
    """Generate a response for translation/grammar intent."""
    inputs = {
        "message": message,
        "source_language": source_language,
        "target_language": target_language,
        "user_context": user_context or "",
        "conversation_history": conversation_history or "",
    }

    translation_crew = TutorTranslationCrew()
    translation_crew.user_id = user_id
    translation_crew.user_token = user_token

    result = await kickoff_with_timeout(
        translation_crew.crew().kickoff_async(inputs=inputs)
    )
    if hasattr(result, "pydantic"):
        return result.pydantic

    return TutorTextResponse(response_text=str(result))


@traceable
async def handle_vocabulary_intent(
    message: str,
    source_language: str,
    target_language: str,
    user_context: str,
    conversation_history: str,
    user_id: str,
    user_token: str,
    trace_session_id: str = "",
) -> TutorVocabularyResponse:
    """Generate a response for vocabulary suggestion intent."""
    inputs = {
        "message": message,
        "source_language": source_language,
        "target_language": target_language,
        "user_context": user_context or "",
        "conversation_history": conversation_history or "",
    }

    vocabulary_crew = TutorVocabularyCrew()
    vocabulary_crew.user_id = user_id
    vocabulary_crew.user_token = user_token

    result = await kickoff_with_timeout(
        vocabulary_crew.crew().kickoff_async(inputs=inputs)
    )
    if hasattr(result, "pydantic"):
        return result.pydantic

    fallback_text = str(result)
    return TutorVocabularyResponse(
        word="",
        translation="",
        example_sentence="",
        response_text=fallback_text,
    )


@app.route("/health", methods=["GET"])
async def health():
    """Health check endpoint."""
    return jsonify({"status": "healthy"}), 200


@app.route("/api/random-phrase", methods=["POST"])
@require_auth
async def get_random_phrase():
    """
    Generate a random phrase based on provided words and user context.

    Request body:
        {
            "words": ["word1", "word2", ...]
        }

    Headers:
        Authorization: Bearer <jwt_token>

    Response:
        {
            "phrase": "generated phrase",
            "words_used": ["word1", "word2"]
        }
    """
    try:
        # Get words from request body
        data = request.get_json()

        if not data or "words" not in data:
            return jsonify({"error": "Request body must include 'words' array"}), 400

        words = data.get("words", [])

        if not isinstance(words, list) or len(words) == 0:
            return jsonify({"error": "'words' must be a non-empty array"}), 400

        # Get user context from Supabase
        user_id = request.user.id
        auth_header = request.headers.get("Authorization")
        token = auth_header.split(" ")[1] if " " in auth_header else auth_header
        user_context = await get_user_context(user_id, token)

        # Generate the phrase
        result = await generate_random_phrase(words, user_context or "")

        return jsonify(result.model_dump()), 200

    except Exception as e:
        log_api_error("/api/random-phrase", e)
        payload, status_code = build_error_response(e)
        return jsonify(payload), status_code


@app.route("/api/translate", methods=["POST"])
@require_auth
async def translate():
    """
    Translate a word with context and examples.

    Request body:
        {
            "word": "hello",
            "source_language": "English",
            "target_language": "Spanish"
        }

    Headers:
        Authorization: Bearer <jwt_token>

    Response:
        {
            "word": "hello",
            "source_language": "English",
            "target_language": "Spanish",
            "primary_translation": "hola",
            "alternative_translations": ["buenos días", "qué tal"],
            "examples": [
                {
                    "sentence": "Hola, ¿cómo estás?",
                    "translation": "Hello, how are you?"
                }
            ],
            "notes": "Used as a casual greeting."
        }
    """
    try:
        # Get data from request body
        data = request.get_json()

        if not data or "word" not in data:
            return jsonify({"error": "Request body must include 'word'"}), 400

        word = data.get("word")
        source_language = data.get("source_language")
        target_language = data.get("target_language")

        if not word:
            return jsonify({"error": "'word' cannot be empty"}), 400

        # Get user profile from Supabase
        user_id = request.user.id
        auth_header = request.headers.get("Authorization")
        token = auth_header.split(" ")[1] if " " in auth_header else auth_header
        user_profile = await get_user_profile(user_id, token)

        # Use profile language preferences if not provided in request
        if not source_language and user_profile:
            source_language = user_profile.get("native_language", "English")
        if not target_language and user_profile:
            target_language = user_profile.get("target_language", "Spanish")
        
        # Default fallback values
        source_language = source_language or "English"
        target_language = target_language or "Spanish"

        user_context = user_profile.get("context", "") if user_profile else ""

        # Generate translation with context
        result = await translate_word(
            word=word,
            source_language=source_language,
            target_language=target_language,
            user_context=user_context or ""
        )

        return jsonify(result.model_dump()), 200

    except Exception as e:
        log_api_error("/api/translate", e)
        payload, status_code = build_error_response(e)
        return jsonify(payload), status_code


@app.route("/api/chat", methods=["POST"])
@require_auth
async def tutor_chat():
    """Handle Smart Tutor chat by routing to specialized crews."""
    try:
        data = request.get_json()

        if not data or "message" not in data:
            return jsonify({"error": "Request body must include 'message'"}), 400

        message = str(data.get("message", "")).strip()
        history = data.get("history", [])
        chat_id = str(data.get("chat_id", "")).strip()
        latest_vocabulary = data.get("latest_vocabulary", {})

        if not message:
            return jsonify({"error": "'message' cannot be empty"}), 400

        if history is None:
            history = []
        if not isinstance(history, list):
            return jsonify({"error": "'history' must be an array of messages"}), 400

        user_id = request.user.id
        auth_header = request.headers.get("Authorization")
        token = auth_header.split(" ")[1] if " " in auth_header else auth_header
        user_profile = await get_user_profile(user_id, token)

        trace_session_id = chat_id or f"chat-session-{user_id}"

        source_language = (
            user_profile.get("native_language", "English")
            if user_profile
            else "English"
        )
        target_language = (
            user_profile.get("target_language", "Spanish")
            if user_profile
            else "Spanish"
        )
        user_context = user_profile.get("context", "") if user_profile else ""
        conversation_history = format_conversation_history(history)

        with using_session(trace_session_id):
            with tracer.start_as_current_span(
                "tutor_chat_handler",
                attributes={
                    SpanAttributes.OPENINFERENCE_SPAN_KIND: "chain",
                    SpanAttributes.SESSION_ID: trace_session_id,
                    "wordpan.chat_id": chat_id,
                    "wordpan.user_id": str(user_id),
                    "wordpan.history_count": len(history),
                    "wordpan.message_length": len(message),
                },
            ) as span:
                trace_id = format(span.get_span_context().trace_id, "032x")

                routing = await route_tutor_message(
                    message=message,
                    source_language=source_language,
                    target_language=target_language,
                    user_context=user_context,
                    conversation_history=conversation_history,
                    trace_session_id=trace_session_id,
                )

                span.set_attribute("wordpan.intent", routing.intent)
                normalized_query = routing.normalized_query or message

                save_requested = is_save_request(message, history)

                if save_requested:
                    if not (
                        isinstance(latest_vocabulary, dict)
                        and has_valid_latest_vocabulary_payload(latest_vocabulary)
                    ):
                        history_fallback = extract_latest_vocabulary_from_history(history)
                        if history_fallback and has_valid_latest_vocabulary_payload(history_fallback):
                            latest_vocabulary = history_fallback

                    if not (
                        isinstance(latest_vocabulary, dict)
                        and has_valid_latest_vocabulary_payload(latest_vocabulary)
                    ):
                        return jsonify(
                            {
                                "code": "SAVE_CONTEXT_MISSING",
                                "intent": "vocabulary",
                                "response_type": "save_confirmation",
                                "message": (
                                    "I don't have a recent word suggestion to save yet. "
                                    "Ask me for a new word first, then say 'save it'."
                                ),
                                "trace_id": trace_id,
                            }
                        ), 400

                    save_message = save_latest_vocabulary_pair(
                        user_id=str(user_id),
                        user_token=token,
                        latest_vocabulary=latest_vocabulary,
                    )
                    return jsonify(
                        {
                            "intent": "vocabulary",
                            "response_type": "save_confirmation",
                            "message": save_message,
                            "trace_id": trace_id,
                        }
                    ), 200

                if routing.intent == "off_topic":
                    return jsonify(
                        {
                            "intent": "off_topic",
                            "response_type": "text",
                            "message": routing.assistant_response,
                            "trace_id": trace_id,
                        }
                    ), 200

                if routing.intent == "vocabulary":

                    vocab_result = await handle_vocabulary_intent(
                        message=normalized_query,
                        source_language=source_language,
                        target_language=target_language,
                        user_context=user_context,
                        conversation_history=conversation_history,
                        user_id=str(user_id),
                        user_token=token,
                        trace_session_id=trace_session_id,
                    )

                    if not save_requested and not has_valid_vocabulary_payload(vocab_result):
                        retry_result = await handle_vocabulary_intent(
                            message=(
                                f"{normalized_query}\n"
                                "Please provide one concrete word suggestion with translation and example sentence."
                            ),
                            source_language=source_language,
                            target_language=target_language,
                            user_context=user_context,
                            conversation_history=conversation_history,
                            user_id=str(user_id),
                            user_token=token,
                            trace_session_id=trace_session_id,
                        )
                        if has_valid_vocabulary_payload(retry_result):
                            vocab_result = retry_result

                    if not save_requested and not has_valid_vocabulary_payload(vocab_result):
                        return jsonify(
                            {
                                "code": "INVALID_MODEL_OUTPUT",
                                "error": "I couldn't generate a concrete word suggestion this time. Please ask again.",
                                "trace_id": trace_id,
                            }
                        ), 502

                    response_type = "vocabulary_card"
                    if save_requested:
                        response_type = "save_confirmation"

                    return jsonify(
                        {
                            "intent": "vocabulary",
                            "response_type": response_type,
                            "message": vocab_result.response_text,
                            "trace_id": trace_id,
                            "vocabulary": {
                                "word": vocab_result.word,
                                "translation": vocab_result.translation,
                                "example_sentence": vocab_result.example_sentence,
                            },
                        }
                    ), 200

                translation_result = await handle_translation_intent(
                message=normalized_query,
                source_language=source_language,
                target_language=target_language,
                user_context=user_context,
                conversation_history=conversation_history,
                    user_id=str(user_id),
                    user_token=token,
                    trace_session_id=trace_session_id,
                )

                response_type = "text"
                if save_requested:
                    response_type = "save_confirmation"

                return jsonify(
                    {
                        "intent": "translation",
                        "response_type": response_type,
                        "message": translation_result.response_text,
                        "trace_id": trace_id,
                    }
                ), 200

    except Exception as e:
        log_api_error("/api/chat", e)
        payload, status_code = build_error_response(e)
        return jsonify(payload), status_code


@app.route("/api/livekit/token", methods=["POST"])
@require_auth
async def get_livekit_token():
    """Create a short-lived LiveKit access token for the authenticated user."""
    try:
        if not os.getenv("LIVEKIT_URL"):
            return jsonify({"error": "LIVEKIT_URL is not configured"}), 500

        if not os.getenv("LIVEKIT_API_KEY") or not os.getenv("LIVEKIT_API_SECRET"):
            return jsonify({"error": "LiveKit API credentials are not configured"}), 500

        data = request.get_json(silent=True) or {}
        requested_room = str(data.get("room_name", "")).strip()
        room_name = requested_room or f"wordpan-voice-{uuid.uuid4().hex[:8]}"

        user_id = str(request.user.id)
        user_email = getattr(request.user, "email", "") or "wordpan-user"
        participant_name = user_email.split("@")[0]
        participant_identity = f"wordpan-{user_id}"

        token = (
            livekit_api.AccessToken()
            .with_identity(participant_identity)
            .with_name(participant_name)
            .with_ttl(datetime.timedelta(minutes=30))
            .with_grants(
                livekit_api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                    can_publish_data=True,
                )
            )
            .to_jwt()
        )

        return jsonify(
            {
                "server_url": os.getenv("LIVEKIT_URL"),
                "room_name": room_name,
                "participant_name": participant_name,
                "participant_token": token,
            }
        ), 200

    except Exception as e:
        log_api_error("/api/livekit/token", e)
        return jsonify({"error": "Failed to create LiveKit token"}), 500


if __name__ == "__main__":
    # Run the Flask app
    port = int(os.getenv("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=True)
