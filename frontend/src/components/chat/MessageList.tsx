import { useEffect, useRef } from 'react'
import type { ChatStatus } from 'ai'

import { MessageBubble } from '@/components/chat/MessageBubble'
import { messageText, type ChatMessage } from '@/lib/chat'

type MessageListProps = {
  messages: ChatMessage[]
  status: ChatStatus
  /** Latest progress update from the server, shown while waiting for the answer. */
  progress: string | null
}

export function MessageList({ messages, status, progress }: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const visible = messages.filter((message) => messageText(message) !== '')
  const lastMessage = messages.at(-1)
  // Thinking until the first words of the reply arrive.
  const isThinking =
    status === 'submitted' ||
    (status === 'streaming' && lastMessage?.role === 'assistant' && messageText(lastMessage) === '')

  // Keep the newest words in view as the reply streams in.
  useEffect(() => {
    const container = scrollRef.current
    if (container) container.scrollTop = container.scrollHeight
  }, [messages, isThinking])

  return (
    <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto">
      <div
        role="log"
        aria-label="Conversation"
        aria-busy={status === 'submitted' || status === 'streaming'}
        className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6"
      >
        {visible.length === 0 && !isThinking && (
          <p className="py-12 text-center text-sm text-muted-foreground">
            No messages yet. Ask your first question below.
          </p>
        )}

        {visible.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            isStreaming={status === 'streaming' && message === lastMessage}
          />
        ))}

        {isThinking && (
          <p className="animate-pulse text-sm text-muted-foreground" role="status">
            {progress ? `${progress}…` : 'Thinking…'}
          </p>
        )}
      </div>
    </div>
  )
}
