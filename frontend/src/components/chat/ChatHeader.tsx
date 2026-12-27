import { useParams } from 'react-router-dom'

import { SidebarTrigger } from '@/components/ui/sidebar'
import { useThreads } from '@/hooks/useThreads'

export function ChatHeader() {
  const { threadId } = useParams()
  const { threads } = useThreads()
  const title = threadId
    ? (threads?.find((thread) => thread.id === threadId)?.title ?? 'Conversation')
    : 'New chat'

  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
      <SidebarTrigger className="text-muted-foreground" />
      <h1 className="truncate text-sm font-medium">{title}</h1>
    </header>
  )
}
