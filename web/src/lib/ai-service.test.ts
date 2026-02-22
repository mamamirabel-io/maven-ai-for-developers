import { beforeEach, describe, expect, it, vi } from 'vitest'
import { sendTutorMessage } from './ai-service'

const { mockGetSession } = vi.hoisted(() => ({
  mockGetSession: vi.fn(),
}))

vi.mock('./supabase', () => ({
  supabase: {
    auth: {
      getSession: mockGetSession,
    },
  },
}))

describe('sendTutorMessage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetSession.mockResolvedValue({
      data: {
        session: {
          access_token: 'test-token',
        },
      },
    })
  })

  it('throws when user is not authenticated', async () => {
    mockGetSession.mockResolvedValueOnce({
      data: {
        session: null,
      },
    })

    await expect(sendTutorMessage('hello', [])).rejects.toThrow(
      'User must be authenticated to chat with tutor'
    )
  })

  it('sends chat_id and latest_vocabulary when provided', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            intent: 'vocabulary',
            response_type: 'text',
            message: 'ok',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      )

    await sendTutorMessage('save it', [], 'chat-123', {
      word: 'merhaba',
      translation: 'hello',
      example_sentence: 'Merhaba arkadaşım.',
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)

    const [, init] = fetchMock.mock.calls[0]
    const body = JSON.parse(String((init as RequestInit).body))

    expect(body.chat_id).toBe('chat-123')
    expect(body.latest_vocabulary).toEqual({
      word: 'merhaba',
      translation: 'hello',
      example_sentence: 'Merhaba arkadaşım.',
    })
  })

  it('maps INVALID_MODEL_OUTPUT to specific user-friendly message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          code: 'INVALID_MODEL_OUTPUT',
          error: 'No valid vocabulary generated',
        }),
        { status: 502, headers: { 'Content-Type': 'application/json' } }
      )
    )

    await expect(sendTutorMessage('give me a word', [])).rejects.toThrow(
      'I could not generate a concrete word suggestion this time. Please ask again.'
    )
  })

  it('maps RATE_LIMITED to a user-friendly message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          code: 'RATE_LIMITED',
          error: 'Rate limit exceeded',
        }),
        { status: 429, headers: { 'Content-Type': 'application/json' } }
      )
    )

    await expect(sendTutorMessage('translate hello', [])).rejects.toThrow(
      'Too many requests right now. Please wait a moment and try again.'
    )
  })

  it('maps TIMEOUT to a user-friendly message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          code: 'TIMEOUT',
          error: 'Request timed out',
        }),
        { status: 504, headers: { 'Content-Type': 'application/json' } }
      )
    )

    await expect(sendTutorMessage('translate hello', [])).rejects.toThrow(
      'The AI service is taking too long to respond. Please try again.'
    )
  })
})
