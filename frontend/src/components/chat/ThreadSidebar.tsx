import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Plus } from 'lucide-react'

import { Logo } from '@/components/Logo'
import { DeleteThreadDialog } from '@/components/chat/DeleteThreadDialog'
import { SignedInUser } from '@/components/chat/SignedInUser'
import { ThreadListItem } from '@/components/chat/ThreadListItem'
import { Button } from '@/components/ui/button'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  useSidebar,
} from '@/components/ui/sidebar'
import { useThreads } from '@/hooks/useThreads'
import type { ThreadSummary } from '@/lib/chat'

const SKELETON_ROWS = 5

export function ThreadSidebar() {
  const { threadId } = useParams()
  const { isMobile, setOpenMobile } = useSidebar()
  const { threads, error, retryLoad } = useThreads()
  const [threadToDelete, setThreadToDelete] = useState<ThreadSummary | null>(null)

  // On phones the sidebar is an overlay, so close it once the user picks somewhere to go.
  function closeOnMobile() {
    if (isMobile) setOpenMobile(false)
  }

  return (
    <>
      <Sidebar>
        <SidebarHeader className="gap-3 p-3">
          <Logo />
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton
                render={<Link to="/chats" onClick={closeOnMobile} />}
                className="border border-dashed"
              >
                <Plus aria-hidden />
                <span>New chat</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Conversations</SidebarGroupLabel>
            <SidebarGroupContent>
              {threads === null && error === null && (
                <div role="status" aria-label="Loading conversations">
                  <SidebarMenu>
                    {Array.from({ length: SKELETON_ROWS }, (_, index) => (
                      <SidebarMenuItem key={index}>
                        <SidebarMenuSkeleton />
                      </SidebarMenuItem>
                    ))}
                  </SidebarMenu>
                </div>
              )}

              {threads === null && error !== null && (
                <div className="space-y-2 px-2 py-1">
                  <p className="text-sm text-destructive" role="alert">
                    {error}
                  </p>
                  <Button variant="outline" size="sm" onClick={retryLoad}>
                    Try again
                  </Button>
                </div>
              )}

              {threads?.length === 0 && (
                <p className="px-2 py-1 text-sm text-muted-foreground">No conversations yet.</p>
              )}

              {threads !== null && threads.length > 0 && (
                <SidebarMenu>
                  {threads.map((thread) => (
                    <ThreadListItem
                      key={thread.id}
                      thread={thread}
                      isActive={thread.id === threadId}
                      onOpen={closeOnMobile}
                      onDelete={setThreadToDelete}
                    />
                  ))}
                </SidebarMenu>
              )}
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>

        <SidebarFooter>
          <SignedInUser />
        </SidebarFooter>
      </Sidebar>

      <DeleteThreadDialog
        thread={threadToDelete}
        isActive={threadToDelete?.id === threadId}
        onClose={() => setThreadToDelete(null)}
      />
    </>
  )
}
