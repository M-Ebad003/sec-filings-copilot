import { useCallback, useEffect, useState, type ReactNode } from 'react'

import { ThreadsContext } from '@/contexts/threads-context'
import {
  createThread as createThreadRequest,
  deleteThread as deleteThreadRequest,
  listThreads,
  type ThreadSummary,
} from '@/lib/chat'
import { errorText } from '@/lib/http'

export function ThreadsProvider({ children }: { children: ReactNode }) {
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Stable so the first-load effect runs once, not on every render.
  const refreshThreads = useCallback(
    () =>
      listThreads()
        .then((next) => {
          setThreads(next)
          setError(null)
        })
        .catch((err: unknown) => setError(errorText(err, 'Could not load conversations.'))),
    [],
  )

  useEffect(() => {
    void refreshThreads()
  }, [refreshThreads])

  function retryLoad() {
    setError(null)
    void refreshThreads()
  }

  async function createThread() {
    const thread = await createThreadRequest()
    // Show it right away; a list that never loaded stays in its loading/error state.
    setThreads((current) => current && [thread, ...current])
    return thread
  }

  async function deleteThread(threadId: string) {
    await deleteThreadRequest(threadId)
    setThreads((current) => current && current.filter((thread) => thread.id !== threadId))
  }

  return (
    <ThreadsContext.Provider
      value={{ threads, error, refreshThreads, retryLoad, createThread, deleteThread }}
    >
      {children}
    </ThreadsContext.Provider>
  )
}
