import { LogOut } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { useSession } from '@/hooks/useSession'
import { supabase } from '@/lib/supabase'

export function SignedInUser() {
  const session = useSession()

  return (
    <div className="flex items-center gap-2 px-1">
      <div className="min-w-0 flex-1">
        <p className="text-xs text-muted-foreground">Signed in as</p>
        <p className="truncate text-sm font-medium">{session?.user.email}</p>
      </div>
      {/* ProtectedRoute sends the user to /login once the session is gone. */}
      <Button variant="ghost" size="sm" onClick={() => void supabase.auth.signOut()}>
        <LogOut aria-hidden />
        Sign out
      </Button>
    </div>
  )
}
