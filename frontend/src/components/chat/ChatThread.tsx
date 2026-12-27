import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useChat } from '@ai-sdk/react'

import { ChatInput } from '@/components/chat/ChatInput'
import { MessageList } from '@/components/chat/MessageList'
import { Button } from '@/components/ui/button'
import { useChatTransport } from '@/hooks/useChatTransport'
import { useThreads } from '@/hooks/useThreads'
import { streamErrorText, type ChatMessage } from '@/lib/chat'

type ChatThreadProps = {
  threadId: string
  initialMessages: ChatMessage[]
}

/** Router state the new-chat page passes along with its first question. */
function initialPromptFrom(state: unknown): string | null {
  if (state && typeof state === 'object' && 'initialPrompt' in state) {
    return typeof state.initialPrompt === 'string' ? state.initialPrompt : null
  }
  return null
}

export function ChatThread({ threadId, initialMessages }: ChatThreadProps) {
  const navigate = useNavigate()
  const { pathname, state } = useLocation()
  const { refreshThreads } = useThreads()
  const [input, setInput] = useState('')
  // What the assistant is doing right now ("Searching AAPL 2024 filings: …"), while it works.
  const [progress, setProgress] = useState<string | null>(null)
  const transport = useChatTransport(threadId)

  const { messages, sendMessage, regenerate, status, error, stop } = useChat<ChatMessage>({
    id: threadId,
    messages: initialMessages,
    transport,
    onData: (part) => {
      if (part.type === 'data-status') setProgress(part.data.message)
    },
    // The backend renames and re-orders the thread when a reply is saved.
    onFinish: () => void refreshThreads(),
  })

  const isBusy = status === 'submitted' || status === 'streaming'

  // Send the question typed on the new-chat page, exactly once (the ref survives StrictMode's re-run).
  const initialPrompt = initialPromptFrom(state)
  const sentInitialPrompt = useRef(false)
  useEffect(() => {
    if (!initialPrompt || sentInitialPrompt.current) return
    sentInitialPrompt.current = true
    // Drop it from history so a reload or Back doesn't ask it again.
    navigate(pathname, { replace: true, state: null })
    setProgress(null)
    void sendMessage({ text: initialPrompt })
  }, [initialPrompt, navigate, pathname, sendMessage])

  function send(text: string) {
    setInput('')
    setProgress(null)
    void sendMessage({ text })
  }

  function retry() {
    setProgress(null)
    void regenerate()
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <MessageList messages={messages} status={status} progress={progress} />

      {error && (
        <div className="mx-auto w-full max-w-3xl px-4 pb-2">
          <div
            className="flex items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            role="alert"
          >
            <p>{streamErrorText(error)}</p>
            <Button variant="outline" size="sm" onClick={retry}>
              Try again
            </Button>
          </div>
        </div>
      )}

      <ChatInput
        value={input}
        onChange={setInput}
        onSend={send}
        isBusy={isBusy}
        onStop={() => void stop()}
      />
    </div>
  )
}
