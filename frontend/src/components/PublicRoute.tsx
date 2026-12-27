import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'

import { SessionLoading } from '@/components/SessionLoading'
import { useSession } from '@/hooks/useSession'

/** Pages for signed-out users, like /login. Signed-in users skip straight to the app. */
export function PublicRoute({ children }: { children: ReactNode }) {
  const session = useSession()

  if (session === undefined) return <SessionLoading />
  if (session) return <Navigate to="/chats" replace />
  return children
}
