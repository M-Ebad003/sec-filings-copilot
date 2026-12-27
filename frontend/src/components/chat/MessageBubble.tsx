import { AssistantMessage } from '@/components/chat/AssistantMessage'
import { messageText, type ChatMessage } from '@/lib/chat'

type MessageBubbleProps = {
  message: ChatMessage
  isStreaming: boolean
}

export function MessageBubble({ message, isStreaming }: MessageBubbleProps) {
  if (message.role !== 'user') {
    return <AssistantMessage message={message} isStreaming={isStreaming} />
  }

  return (
    <div className="flex justify-end">
      <p className="max-w-[80%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap text-secondary-foreground">
        <span className="sr-only">You: </span>
        {messageText(message)}
      </p>
    </div>
  )
}
