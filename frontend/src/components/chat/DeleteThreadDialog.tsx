import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { FormError } from '@/components/FormError'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { useThreads } from '@/hooks/useThreads'
import type { ThreadSummary } from '@/lib/chat'
import { errorText } from '@/lib/http'

type DeleteThreadDialogProps = {
  /** The thread to confirm deleting; `null` keeps the dialog closed. */
  thread: ThreadSummary | null
  /** Whether that thread is the one currently open. */
  isActive: boolean
  onClose: () => void
}

export function DeleteThreadDialog({ thread, isActive, onClose }: DeleteThreadDialogProps) {
  const navigate = useNavigate()
  const { deleteThread } = useThreads()
  const [isDeleting, setIsDeleting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function close() {
    setError(null)
    onClose()
  }

  async function confirmDelete() {
    if (!thread) return
    setIsDeleting(true)
    setError(null)
    try {
      await deleteThread(thread.id)
      if (isActive) navigate('/chats', { replace: true })
      close()
    } catch (err) {
      setError(errorText(err, 'Could not delete this conversation.'))
    } finally {
      setIsDeleting(false)
    }
  }

  return (
    <AlertDialog
      open={thread !== null}
      onOpenChange={(open) => {
        if (!open && !isDeleting) close()
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
          <AlertDialogDescription>
            “{thread?.title}” and all its messages will be deleted. This cannot be undone.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <FormError message={error} />
        <AlertDialogFooter>
          <AlertDialogCancel disabled={isDeleting}>Cancel</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            disabled={isDeleting}
            onClick={() => void confirmDelete()}
          >
            {isDeleting ? 'Deleting…' : 'Delete'}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
