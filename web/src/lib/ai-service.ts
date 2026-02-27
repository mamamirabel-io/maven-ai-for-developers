import { supabase } from './supabase'

const AI_SERVICE_URL = import.meta.env.VITE_AI_SERVICE_URL || 'http://localhost:8000'
const AI_REQUEST_TIMEOUT_MS = 45000

interface ApiErrorPayload {
  error?: string
  code?: string
}

export interface RandomPhraseResponse {
  phrase: string
  words_used: string[]
}

export interface ExampleSentence {
  sentence: string
  translation: string
}

export interface TranslationResponse {
  word: string
  source_language: string
  target_language: string
  primary_translation: string
  alternative_translations: string[]
  examples: ExampleSentence[]
  notes: string
}

export interface ChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface TutorChatResponse {
  intent: 'translation' | 'vocabulary' | 'off_topic'
  response_type: 'text' | 'vocabulary_card' | 'save_confirmation'
  message: string
  vocabulary?: {
    word: string
    translation: string
    example_sentence: string
  }
}

export interface LatestVocabularyPayload {
  word: string
  translation: string
  example_sentence?: string
}

export interface LiveKitConnectionDetails {
  server_url: string
  room_name: string
  participant_name: string
  participant_token: string
}

function mapApiError(status: number, payload: ApiErrorPayload): string {
  const code = payload.code || ''
  const backendMessage = payload.error

  if (status === 429 || code === 'RATE_LIMITED') {
    return 'Too many requests right now. Please wait a moment and try again.'
  }

  if (status === 504 || code === 'TIMEOUT') {
    return 'The AI service is taking too long to respond. Please try again.'
  }

  if (status === 502 || code === 'INVALID_MODEL_OUTPUT') {
    return 'I could not generate a concrete word suggestion this time. Please ask again.'
  }

  if (status >= 500 || code === 'AI_SERVICE_ERROR') {
    return 'The AI service is temporarily unavailable. Please try again shortly.'
  }

  if (status === 400 || code === 'SAVE_CONTEXT_MISSING') {
    return 'I do not have a recent word to save yet. Ask for a new word first, then say "save it".'
  }

  return backendMessage || 'Request failed. Please try again.'
}

async function fetchWithTimeout(
  input: RequestInfo | URL,
  init: RequestInit,
  timeoutMs = AI_REQUEST_TIMEOUT_MS
): Promise<Response> {
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs)

  try {
    return await fetch(input, {
      ...init,
      signal: controller.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new Error('The request timed out. Please try again.')
    }

    throw new Error('Unable to reach the AI service. Please check your connection and try again.')
  } finally {
    window.clearTimeout(timeoutId)
  }
}

/**
 * Generate a random phrase using the AI service
 * @param words - Array of words to use in the phrase
 * @returns Promise with the generated phrase and words used
 */
export async function generateRandomPhrase(words: string[]): Promise<RandomPhraseResponse> {
  // Get the current session token
  const { data: { session } } = await supabase.auth.getSession()

  if (!session) {
    throw new Error('User must be authenticated to generate phrases')
  }

  const response = await fetchWithTimeout(`${AI_SERVICE_URL}/api/random-phrase`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${session.access_token}`,
    },
    body: JSON.stringify({ words }),
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ error: 'Unknown error' })) as ApiErrorPayload
    throw new Error(mapApiError(response.status, errorData))
  }

  return response.json()
}

/**
 * Translate a word with context and examples using the AI service
 * @param word - The word to translate
 * @param sourceLanguage - Source language (optional, uses user preference if not provided)
 * @param targetLanguage - Target language (optional, uses user preference if not provided)
 * @returns Promise with translation, examples, and notes
 */
export async function translateWord(
  word: string,
  sourceLanguage?: string,
  targetLanguage?: string
): Promise<TranslationResponse> {
  // Get the current session token
  const { data: { session } } = await supabase.auth.getSession()

  if (!session) {
    throw new Error('User must be authenticated to translate words')
  }

  const response = await fetchWithTimeout(`${AI_SERVICE_URL}/api/translate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${session.access_token}`,
    },
    body: JSON.stringify({
      word,
      ...(sourceLanguage && { source_language: sourceLanguage }),
      ...(targetLanguage && { target_language: targetLanguage }),
    }),
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ error: 'Unknown error' })) as ApiErrorPayload
    throw new Error(mapApiError(response.status, errorData))
  }

  return response.json()
}

/**
 * Send a message to the tutor router endpoint.
 * @param message - Current user message
 * @param history - Full conversation history
 */
export async function sendTutorMessage(
  message: string,
  history: ChatHistoryMessage[],
  chatId?: string,
  latestVocabulary?: LatestVocabularyPayload
): Promise<TutorChatResponse> {
  const { data: { session } } = await supabase.auth.getSession()

  if (!session) {
    throw new Error('User must be authenticated to chat with tutor')
  }

  const response = await fetchWithTimeout(`${AI_SERVICE_URL}/api/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${session.access_token}`,
    },
    body: JSON.stringify({
      message,
      history,
      ...(chatId ? { chat_id: chatId } : {}),
      ...(latestVocabulary ? { latest_vocabulary: latestVocabulary } : {}),
    }),
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ error: 'Unknown error' })) as ApiErrorPayload
    throw new Error(mapApiError(response.status, errorData))
  }

  return response.json()
}

export async function createLiveKitConnection(roomName?: string): Promise<LiveKitConnectionDetails> {
  const { data: { session } } = await supabase.auth.getSession()

  if (!session) {
    throw new Error('User must be authenticated to start the voice game')
  }

  const response = await fetchWithTimeout(`${AI_SERVICE_URL}/api/livekit/token`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${session.access_token}`,
    },
    body: JSON.stringify({
      ...(roomName ? { room_name: roomName } : {}),
    }),
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({ error: 'Unknown error' })) as ApiErrorPayload
    throw new Error(errorData.error || 'Failed to create voice session')
  }

  return response.json()
}
