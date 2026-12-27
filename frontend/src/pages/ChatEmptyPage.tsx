import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { FormError } from '@/components/FormError'
import { ChatInput } from '@/components/chat/ChatInput'
import { useThreads } from '@/hooks/useThreads'
import { errorText } from '@/lib/http'

/** New chat: the thread is only created once the first question is sent. */
export function ChatEmptyPage() {
  const navigate = useNavigate()
  const { createThread } = useThreads()
  const [input, setInput] = useState('')
  const [isStarting, setIsStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function start(text: string) {
    setIsStarting(true)
    setError(null)
    try {
      const thread = await createThread()
      // The thread page sends this question once it has loaded.
      navigate(`/chats/${thread.id}`, { state: { initialPrompt: text } })
    } catch (err) {
      setError(errorText(err, 'Could not start a conversation.'))
      setIsStarting(false)
    }
  }

  return (
    <div className="flex flex-1 flex-col justify-center gap-6 py-6">
      <div className="space-y-1.5 px-4 text-center">
        <h2 className="text-2xl font-semibold tracking-tight">What do you want to know?</h2>
        <p className="text-sm text-muted-foreground">Ask a question about SEC filings.</p>
      </div>
      <div className="space-y-2">
        <ChatInput
          value={input}
          onChange={setInput}
          onSend={(text) => void start(text)}
          isBusy={isStarting}
        />
        <div className="mx-auto w-full max-w-3xl px-4 text-center">
          <FormError message={error} />
        </div>
      </div>
    </div>
  )
}
