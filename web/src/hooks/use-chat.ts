import { useCallback, useEffect, useMemo, useState } from 'react'
import { supabase } from '@/lib/supabase'
import { useUser } from '@/contexts/UserContext'
import { sendTutorMessage } from '@/lib/ai-service'
import { toast } from 'sonner'

type MessageRole = 'user' | 'assistant'

export interface Chat {
  id: string
  user_id: string
  title: string
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  id: string
  chat_id: string
  user_id: string
  role: MessageRole
  content: string
  created_at: string
  response_type?: 'text' | 'vocabulary_card' | 'save_confirmation'
  vocabulary?: {
    word: string
    translation: string
    example_sentence?: string
  } | null
}

function isSaveRequest(content: string): boolean {
  const lowered = content.trim().toLowerCase()
  const saveMarkers = ['save', 'save it', 'add to my list', 'add to flashcard', 'add to deck']
  return saveMarkers.some((marker) => lowered.includes(marker))
}

function isAffirmativeReply(content: string): boolean {
  const lowered = content.trim().toLowerCase()
  const affirmativeSet = new Set([
    'yes',
    'yeah',
    'yep',
    'sure',
    'ok',
    'okay',
    'please do',
    'do it',
    'sounds good',
    'absolutely',
  ])
  return affirmativeSet.has(lowered)
}

function assistantRecentlyPromptedSave(messages: ChatMessage[]): boolean {
  const promptMarkers = [
    'would you like to save',
    'save this word pair',
    'save this pair',
    'save it',
    'add to your flashcard',
    'add it to your',
  ]

  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index]
    if (message.role !== 'assistant') continue

    const content = message.content.trim().toLowerCase()
    if (!content) continue

    return promptMarkers.some((marker) => content.includes(marker))
  }

  return false
}

function isContextualSaveRequest(content: string, messages: ChatMessage[]): boolean {
  return isSaveRequest(content) || (isAffirmativeReply(content) && assistantRecentlyPromptedSave(messages))
}

function extractVocabularyFromText(content: string): { word: string; translation: string } | null {
  const text = content.trim()
  if (!text) return null

  const lowered = text.toLowerCase()
  if (
    lowered.includes("i've saved") ||
    lowered.includes('already in your flashcard deck') ||
    lowered.includes('saved to your flashcard deck')
  ) {
    return null
  }

  const patterns: RegExp[] = [
    /word:\s*([^,.;\n]+),\s*which\s+translates\s+to\s+([^,.;\n]+)/i,
    /'([^']+)'\s+translates\s+to\s+'([^']+)'/i,
    /\b([^\s,.;:]{2,})\b\s*(?:→|->)\s*\b([^\s,.;:]{2,})\b/i,
    /\b([^\s,.;:]{2,})\b\s+means\s+\b([^\s,.;:]{2,})\b/i,
  ]

  for (const pattern of patterns) {
    const match = text.match(pattern)
    if (!match) continue

    const word = (match[1] || '').trim()
    const translation = (match[2] || '').trim()

    if (word && translation) {
      return { word, translation }
    }
  }

  return null
}

export function useChat() {
  const { user } = useUser()
  const [chats, setChats] = useState<Chat[]>([])
  const [selectedChatId, setSelectedChatId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loadingChats, setLoadingChats] = useState(true)
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [latestVocabularyByChat, setLatestVocabularyByChat] = useState<
    Record<string, { word: string; translation: string; example_sentence?: string }>
  >({})

  const selectedChat = useMemo(
    () => chats.find((chat) => chat.id === selectedChatId) || null,
    [chats, selectedChatId]
  )

  const fetchChats = useCallback(async () => {
    if (!user) return

    try {
      setLoadingChats(true)
      setError(null)

      const { data, error: chatsError } = await supabase
        .from('chats')
        .select('*')
        .eq('user_id', user.id)
        .order('updated_at', { ascending: false })

      if (chatsError) throw chatsError

      const nextChats = (data || []) as Chat[]
      setChats(nextChats)

      if (nextChats.length === 0) {
        setSelectedChatId(null)
        setMessages([])
        return
      }

      setSelectedChatId((currentSelection) => {
        if (!currentSelection) return nextChats[0].id
        const stillExists = nextChats.some((chat) => chat.id === currentSelection)
        return stillExists ? currentSelection : nextChats[0].id
      })
    } catch (err) {
      console.error('Failed to fetch chats:', err)
      setError(err instanceof Error ? err.message : 'Failed to fetch chats')
    } finally {
      setLoadingChats(false)
    }
  }, [user])

  const fetchMessages = useCallback(
    async (chatId: string) => {
      if (!user) return

      try {
        setLoadingMessages(true)
        setError(null)

        const { data, error: messagesError } = await supabase
          .from('chat_messages')
          .select('*')
          .eq('chat_id', chatId)
          .eq('user_id', user.id)
          .order('created_at', { ascending: true })

        if (messagesError) throw messagesError

        const normalizedMessages: ChatMessage[] = (data || []).map((item) => {
          const normalizedResponseType =
            item.role === 'assistant'
              ? ((item.response_type as ChatMessage['response_type']) || 'text')
              : 'text'

          const vocabularyPayload =
            item.vocabulary &&
            typeof item.vocabulary === 'object' &&
            typeof item.vocabulary.word === 'string' &&
            typeof item.vocabulary.translation === 'string'
              ? {
                  word: item.vocabulary.word,
                  translation: item.vocabulary.translation,
                  example_sentence:
                    typeof item.vocabulary.example_sentence === 'string'
                      ? item.vocabulary.example_sentence
                      : '',
                }
              : null

          return {
            ...item,
            response_type: normalizedResponseType,
            vocabulary: vocabularyPayload,
          } as ChatMessage
        })

        setMessages(normalizedMessages)
      } catch (err) {
        console.error('Failed to fetch messages:', err)
        setError(err instanceof Error ? err.message : 'Failed to fetch messages')
      } finally {
        setLoadingMessages(false)
      }
    },
    [user]
  )

  const createChat = useCallback(async () => {
    if (!user) return null

    try {
      setError(null)

      const title = `Chat ${new Date().toLocaleString()}`
      const { data, error: createError } = await supabase
        .from('chats')
        .insert({
          user_id: user.id,
          title,
        })
        .select('*')
        .single()

      if (createError) throw createError

      const newChat = data as Chat
      setChats((currentChats) => [newChat, ...currentChats])
      setSelectedChatId(newChat.id)
      setMessages([])
      return newChat
    } catch (err) {
      console.error('Failed to create chat:', err)
      setError(err instanceof Error ? err.message : 'Failed to create chat')
      return null
    }
  }, [user])

  const deleteChat = useCallback(
    async (chatId: string) => {
      if (!user) return

      try {
        setError(null)

        const { error: deleteError } = await supabase
          .from('chats')
          .delete()
          .eq('id', chatId)
          .eq('user_id', user.id)

        if (deleteError) throw deleteError

        setChats((currentChats) => {
          const remainingChats = currentChats.filter((chat) => chat.id !== chatId)
          if (selectedChatId === chatId) {
            setSelectedChatId(remainingChats[0]?.id || null)
            setMessages([])
          }
          return remainingChats
        })
      } catch (err) {
        console.error('Failed to delete chat:', err)
        setError(err instanceof Error ? err.message : 'Failed to delete chat')
      }
    },
    [selectedChatId, user]
  )

  const sendUserMessage = useCallback(
    async (content: string) => {
      if (!user || !selectedChatId || !content.trim()) return

      try {
        setSending(true)
        setError(null)

        const { data, error: insertError } = await supabase
          .from('chat_messages')
          .insert({
            chat_id: selectedChatId,
            user_id: user.id,
            role: 'user',
            content: content.trim(),
          })
          .select('*')
          .single()

        if (insertError) throw insertError

        const newMessage = data as ChatMessage
        setMessages((currentMessages) => [...currentMessages, newMessage])

        const historyForTutor = [...messages, newMessage].map((message) => ({
          role: message.role,
          content: message.content,
        }))

        const cachedVocabulary = latestVocabularyByChat[selectedChatId]
        let fallbackVocabulary = cachedVocabulary

        if (!fallbackVocabulary && isContextualSaveRequest(newMessage.content, messages)) {
          const latestAssistantMessage = [...messages]
            .reverse()
            .find((message) => message.role === 'assistant' && message.response_type !== 'save_confirmation')

          const parsed = latestAssistantMessage
            ? extractVocabularyFromText(latestAssistantMessage.content)
            : null

          if (parsed) {
            fallbackVocabulary = {
              word: parsed.word,
              translation: parsed.translation,
            }
          }
        }

        const tutorResponse = await sendTutorMessage(
          newMessage.content,
          historyForTutor,
          selectedChatId,
          fallbackVocabulary
        )

        if (
          tutorResponse.vocabulary &&
          tutorResponse.vocabulary.word?.trim() &&
          tutorResponse.vocabulary.translation?.trim()
        ) {
          setLatestVocabularyByChat((current) => ({
            ...current,
            [selectedChatId]: {
              word: tutorResponse.vocabulary?.word || '',
              translation: tutorResponse.vocabulary?.translation || '',
              example_sentence: tutorResponse.vocabulary?.example_sentence || '',
            },
          }))
        }

        if (tutorResponse.response_type === 'save_confirmation') {
          toast.success(tutorResponse.message)
        }

        let assistantData: ChatMessage | null = null

        const assistantInsertWithMetadata = await supabase
          .from('chat_messages')
          .insert({
            chat_id: selectedChatId,
            user_id: user.id,
            role: 'assistant',
            content: tutorResponse.message,
            response_type: tutorResponse.response_type,
            vocabulary: tutorResponse.vocabulary || null,
          })
          .select('*')
          .single()

        if (assistantInsertWithMetadata.error) {
          const message = String(assistantInsertWithMetadata.error.message || '').toLowerCase()
          const missingMetadataColumns =
            message.includes('response_type') ||
            message.includes('vocabulary') ||
            message.includes('column')

          if (!missingMetadataColumns) throw assistantInsertWithMetadata.error

          const assistantInsertFallback = await supabase
            .from('chat_messages')
            .insert({
              chat_id: selectedChatId,
              user_id: user.id,
              role: 'assistant',
              content: tutorResponse.message,
            })
            .select('*')
            .single()

          if (assistantInsertFallback.error) throw assistantInsertFallback.error
          assistantData = assistantInsertFallback.data as ChatMessage
        } else {
          assistantData = assistantInsertWithMetadata.data as ChatMessage
        }

        const assistantMessage = {
          ...(assistantData as ChatMessage),
          response_type: tutorResponse.response_type,
          vocabulary: tutorResponse.vocabulary || null,
        } as ChatMessage
        setMessages((currentMessages) => [...currentMessages, assistantMessage])

        await fetchChats()
      } catch (err) {
        console.error('Failed to send message:', err)
        setError(err instanceof Error ? err.message : 'Failed to send message')
      } finally {
        setSending(false)
      }
    },
    [fetchChats, latestVocabularyByChat, messages, selectedChatId, user]
  )

  const saveLatestFromCard = useCallback(async () => {
    if (!user || !selectedChatId) return

    try {
      setSending(true)
      setError(null)

      const cachedVocabulary = latestVocabularyByChat[selectedChatId]
      let fallbackVocabulary = cachedVocabulary

      if (!fallbackVocabulary) {
        const latestAssistantMessage = [...messages]
          .reverse()
          .find((message) => message.role === 'assistant' && message.response_type !== 'save_confirmation')

        if (latestAssistantMessage?.vocabulary?.word && latestAssistantMessage?.vocabulary?.translation) {
          fallbackVocabulary = {
            word: latestAssistantMessage.vocabulary.word,
            translation: latestAssistantMessage.vocabulary.translation,
            example_sentence: latestAssistantMessage.vocabulary.example_sentence || '',
          }
        } else if (latestAssistantMessage) {
          const parsed = extractVocabularyFromText(latestAssistantMessage.content)
          if (parsed) {
            fallbackVocabulary = {
              word: parsed.word,
              translation: parsed.translation,
            }
          }
        }
      }

      const historyForTutor = messages.map((message) => ({
        role: message.role,
        content: message.content,
      }))

      const tutorResponse = await sendTutorMessage(
        'save it',
        historyForTutor,
        selectedChatId,
        fallbackVocabulary
      )

      if (tutorResponse.response_type === 'save_confirmation') {
        toast.success(tutorResponse.message)
      }

      let assistantData: ChatMessage | null = null

      const assistantInsertWithMetadata = await supabase
        .from('chat_messages')
        .insert({
          chat_id: selectedChatId,
          user_id: user.id,
          role: 'assistant',
          content: tutorResponse.message,
          response_type: tutorResponse.response_type,
          vocabulary: tutorResponse.vocabulary || null,
        })
        .select('*')
        .single()

      if (assistantInsertWithMetadata.error) {
        const message = String(assistantInsertWithMetadata.error.message || '').toLowerCase()
        const missingMetadataColumns =
          message.includes('response_type') ||
          message.includes('vocabulary') ||
          message.includes('column')

        if (!missingMetadataColumns) throw assistantInsertWithMetadata.error

        const assistantInsertFallback = await supabase
          .from('chat_messages')
          .insert({
            chat_id: selectedChatId,
            user_id: user.id,
            role: 'assistant',
            content: tutorResponse.message,
          })
          .select('*')
          .single()

        if (assistantInsertFallback.error) throw assistantInsertFallback.error
        assistantData = assistantInsertFallback.data as ChatMessage
      } else {
        assistantData = assistantInsertWithMetadata.data as ChatMessage
      }

      const assistantMessage = {
        ...(assistantData as ChatMessage),
        response_type: tutorResponse.response_type,
        vocabulary: tutorResponse.vocabulary || null,
      } as ChatMessage

      setMessages((currentMessages) => [...currentMessages, assistantMessage])
      await fetchChats()
    } catch (err) {
      console.error('Failed to save from card:', err)
      setError(err instanceof Error ? err.message : 'Failed to save word to list')
    } finally {
      setSending(false)
    }
  }, [fetchChats, latestVocabularyByChat, messages, selectedChatId, user])

  useEffect(() => {
    if (user) {
      fetchChats()
    }
  }, [fetchChats, user])

  useEffect(() => {
    if (selectedChatId) {
      fetchMessages(selectedChatId)
    } else {
      setMessages([])
    }
  }, [fetchMessages, selectedChatId])

  return {
    chats,
    selectedChat,
    selectedChatId,
    setSelectedChatId,
    messages,
    loadingChats,
    loadingMessages,
    sending,
    error,
    createChat,
    deleteChat,
    sendUserMessage,
    saveLatestFromCard,
    refreshChats: fetchChats,
  }
}