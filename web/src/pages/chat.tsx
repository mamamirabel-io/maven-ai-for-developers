import { useEffect, useMemo, useState } from 'react'
import { IconCheck, IconPlus, IconSend, IconTrash } from '@tabler/icons-react'
import { useChat } from '@/hooks/use-chat'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'

function formatChatTimestamp(dateString: string) {
  return new Date(dateString).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function ChatPage() {
  const {
    chats,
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
  } = useChat()

  const [draftMessage, setDraftMessage] = useState('')
  const [savedCardMessageIds, setSavedCardMessageIds] = useState<Set<string>>(new Set())

  const orderedChats = useMemo(
    () => [...chats].sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()),
    [chats]
  )

  const handleCreateChat = async () => {
    await createChat()
  }

  const handleDeleteChat = async (chatId: string) => {
    await deleteChat(chatId)
  }

  const handleSendMessage = async () => {
    if (!selectedChatId || !draftMessage.trim()) return
    await sendUserMessage(draftMessage)
    setDraftMessage('')
  }

  useEffect(() => {
    setSavedCardMessageIds(new Set())
  }, [selectedChatId])

  const handleSaveFromCard = async (messageId: string) => {
    setSavedCardMessageIds((current) => {
      const next = new Set(current)
      next.add(messageId)
      return next
    })

    await saveLatestFromCard()
  }

  return (
    <div className="container mx-auto py-8">
      <Card>
        <CardHeader>
          <CardTitle>Chat</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid gap-4 md:grid-cols-[280px_1fr]">
            <div className="space-y-3">
              <Button className="w-full" onClick={handleCreateChat}>
                <IconPlus className="mr-2 size-4" />
                New Chat
              </Button>

              <div className="border rounded-md h-[520px] overflow-y-auto p-2 space-y-2">
                {loadingChats ? (
                  <p className="text-sm text-muted-foreground p-2">Loading chats...</p>
                ) : orderedChats.length === 0 ? (
                  <p className="text-sm text-muted-foreground p-2">No chats yet. Create a new chat.</p>
                ) : (
                  orderedChats.map((chat) => (
                    <div
                      key={chat.id}
                      className={`rounded-md border p-2 ${selectedChatId === chat.id ? 'bg-accent' : 'bg-background'}`}
                    >
                      <div className="flex items-start gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedChatId(chat.id)}
                          className="flex-1 text-left"
                        >
                          <p className="text-sm font-medium truncate">{chat.title}</p>
                          <p className="text-xs text-muted-foreground">{formatChatTimestamp(chat.updated_at)}</p>
                        </button>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => handleDeleteChat(chat.id)}
                          aria-label="Delete chat"
                        >
                          <IconTrash className="size-4" />
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="space-y-3">
              <div className="border rounded-md h-[520px] overflow-y-auto p-4 space-y-3 bg-muted/20">
                {!selectedChatId ? (
                  <p className="text-sm text-muted-foreground">Select a chat or create a new one to get started.</p>
                ) : loadingMessages ? (
                  <p className="text-sm text-muted-foreground">Loading messages...</p>
                ) : messages.length === 0 ? (
                  <p className="text-sm text-muted-foreground">This chat is empty.</p>
                ) : (
                  <>
                    {messages.map((message) => (
                      <div
                        key={message.id}
                        className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        {message.role === 'assistant' && message.response_type === 'vocabulary_card' && message.vocabulary ? (
                          <div className="max-w-[85%] rounded-lg border bg-card px-3 py-3 space-y-3">
                            <div>
                              <p className="text-xs uppercase tracking-wide text-muted-foreground">New Word</p>
                              <p className="text-lg font-semibold">{message.vocabulary.word}</p>
                              <p className="text-sm text-muted-foreground">{message.vocabulary.translation}</p>
                            </div>

                            {message.vocabulary.example_sentence ? (
                              <p className="text-sm">{message.vocabulary.example_sentence}</p>
                            ) : null}

                            <div className="flex items-center justify-between gap-2">
                              <p className="text-xs text-muted-foreground">{message.content}</p>
                              {!savedCardMessageIds.has(message.id) ? (
                                <Button size="sm" onClick={() => void handleSaveFromCard(message.id)} disabled={sending}>
                                  Add to my list
                                </Button>
                              ) : null}
                            </div>
                          </div>
                        ) : message.role === 'assistant' && message.response_type === 'save_confirmation' ? (
                          <div className="max-w-[85%] rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-900 flex items-start gap-2">
                            <IconCheck className="size-4 mt-0.5" />
                            <span>{message.content}</span>
                          </div>
                        ) : (
                          <div
                            className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
                              message.role === 'user'
                                ? 'bg-primary text-primary-foreground'
                                : 'bg-card border'
                            }`}
                          >
                            {message.content}
                          </div>
                        )}
                      </div>
                    ))}
                    {sending && (
                      <div className="flex justify-start">
                        <div className="max-w-[85%] rounded-lg px-3 py-2 text-sm bg-card border text-muted-foreground">
                          Tutor is typing...
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>

              <div className="flex gap-2">
                <Input
                  placeholder={selectedChatId ? 'Type a message...' : 'Create a chat first'}
                  value={draftMessage}
                  onChange={(event) => setDraftMessage(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      void handleSendMessage()
                    }
                  }}
                  disabled={!selectedChatId || sending}
                />
                <Button onClick={handleSendMessage} disabled={!selectedChatId || !draftMessage.trim() || sending}>
                  <IconSend className="size-4" />
                </Button>
              </div>

              {error && <p className="text-sm text-destructive">{error}</p>}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}