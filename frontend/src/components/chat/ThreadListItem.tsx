import { Link } from 'react-router-dom'
import { Trash2 } from 'lucide-react'

import { SidebarMenuAction, SidebarMenuButton, SidebarMenuItem } from '@/components/ui/sidebar'
import type { ThreadSummary } from '@/lib/chat'

type ThreadListItemProps = {
  thread: ThreadSummary
  isActive: boolean
  onOpen: () => void
  onDelete: (thread: ThreadSummary) => void
}

export function ThreadListItem({ thread, isActive, onOpen, onDelete }: ThreadListItemProps) {
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        isActive={isActive}
        aria-current={isActive ? 'page' : undefined}
        render={<Link to={`/chats/${thread.id}`} onClick={onOpen} />}
      >
        <span className="truncate">{thread.title}</span>
      </SidebarMenuButton>
      <SidebarMenuAction
        showOnHover
        aria-label={`Delete conversation: ${thread.title}`}
        className="hover:text-destructive"
        onClick={() => onDelete(thread)}
      >
        <Trash2 aria-hidden />
      </SidebarMenuAction>
    </SidebarMenuItem>
  )
}
