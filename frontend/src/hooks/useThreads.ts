import { useContext } from 'react'

import { ThreadsContext } from '@/contexts/threads-context'

/** The signed-in user's threads, shared by the sidebar and the chat pages. */
export function useThreads() {
  const context = useContext(ThreadsContext)
  if (!context) {
    throw new Error('useThreads must be used inside ThreadsProvider')
  }
  return context
}
