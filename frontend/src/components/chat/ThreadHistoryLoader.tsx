import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { ChatThread } from '@/components/chat/ChatThread'
import { Button } from '@/components/ui/button'
import { getThreadMessages, type ChatMessage } from '@/lib/chat'
import { ApiError, errorText } from '@/lib/http'

type HistoryState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; messages: ChatMessage[] }

/** Loads a thread's saved messages, then hands them to the live chat. Key it by thread id. */
export function ThreadHistoryLoader({ threadId }: { threadId: string }) {
  const navigate = useNavigate()
  const [history, setHistory] = useState<HistoryState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let ignore = false
    getThreadMessages(threadId)
      .then((messages) => {
        if (!ignore) setHistory({ status: 'ready', messages })
      })
      .catch((error: unknown) => {
        if (ignore) return
        // Missing, or not this user's: the backend answers 404 for both.
        if (error instanceof ApiError && error.status === 404) {
          navigate('/chats', { replace: true })
          return
        }
        setHistory({ status: 'error', message: errorText(error, 'Could not load this conversation.') })
      })
    return () => {
      ignore = true
    }
  }, [threadId, attempt, navigate])

  function retry() {
    setHistory({ status: 'loading' })
    setAttempt((count) => count + 1)
  }

  if (history.status === 'loading') {
    return (
      <p className="m-auto text-sm text-muted-foreground" role="status">
        Loading conversation…
      </p>
    )
  }

  if (history.status === 'error') {
    return (
      <div className="m-auto space-y-3 p-6 text-center">
        <p className="text-sm text-destructive" role="alert">
          {history.message}
        </p>
        <Button variant="outline" size="sm" onClick={retry}>
          Try again
        </Button>
      </div>
    )
  }

  return <ChatThread threadId={threadId} initialMessages={history.messages} />
}
