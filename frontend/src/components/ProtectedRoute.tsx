import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'

import { SessionLoading } from '@/components/SessionLoading'
import { useSession } from '@/hooks/useSession'

/** Pages for signed-in users only. Everyone else goes to /login. */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const session = useSession()

  if (session === undefined) return <SessionLoading />
  if (!session) return <Navigate to="/login" replace />
  return children
}
