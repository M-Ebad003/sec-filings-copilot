import { Outlet } from 'react-router-dom'

import { ChatHeader } from '@/components/chat/ChatHeader'
import { ThreadSidebar } from '@/components/chat/ThreadSidebar'
import { ThreadsProvider } from '@/components/chat/ThreadsProvider'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'

/** Shell for every /chats page: thread sidebar on the left, the page on the right. */
export function ChatLayout() {
  return (
    <ThreadsProvider>
      <SidebarProvider>
        <ThreadSidebar />
        <SidebarInset className="h-svh min-h-0">
          <ChatHeader />
          <div className="flex min-h-0 flex-1 flex-col">
            <Outlet />
          </div>
        </SidebarInset>
      </SidebarProvider>
    </ThreadsProvider>
  )
}
