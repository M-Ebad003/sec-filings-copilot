import { Navigate, useParams } from 'react-router-dom'

import { ThreadHistoryLoader } from '@/components/chat/ThreadHistoryLoader'

export function ChatThreadPage() {
  const { threadId } = useParams()
  if (!threadId) return <Navigate to="/chats" replace />

  // A new key per thread resets history and chat state when switching threads.
  return <ThreadHistoryLoader key={threadId} threadId={threadId} />
}
