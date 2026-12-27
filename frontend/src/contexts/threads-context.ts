import { createContext } from 'react'

import type { ThreadSummary } from '@/lib/chat'

export type ThreadsContextValue = {
  /** `null` until the first load succeeds. */
  threads: ThreadSummary[] | null
  /** Set only when the list could not be loaded at all. */
  error: string | null
  refreshThreads: () => Promise<void>
  retryLoad: () => void
  createThread: () => Promise<ThreadSummary>
  deleteThread: (threadId: string) => Promise<void>
}

export const ThreadsContext = createContext<ThreadsContextValue | null>(null)
