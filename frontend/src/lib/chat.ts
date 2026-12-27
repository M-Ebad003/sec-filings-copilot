import type { UIMessage } from 'ai'

import { api } from '@/lib/api'
import type { Citation } from '@/lib/citations'
import { ApiError, errorText, UNREACHABLE_TEXT } from '@/lib/http'

/** A chat message plus the two extra part types our backend streams. */
export type ChatMessage = UIMessage<
  unknown,
  { status: { message: string }; citations: { citations: Citation[] } }
>

export type ThreadSummary = {
  id: string
  title: string
  createdAt: string
  updatedAt: string
}

// The backend rejects longer questions with a 422, so stop them in the input instead.
export const MAX_MESSAGE_CHARS = 4000

const STREAM_FAILED = 'Something went wrong while answering.'

export async function listThreads(): Promise<ThreadSummary[]> {
  const response = await api.get<{ threads: ThreadSummary[] }>('/chat/threads')
  return response.threads
}

export function createThread(): Promise<ThreadSummary> {
  return api.post<ThreadSummary>('/chat/threads', {})
}

export async function deleteThread(threadId: string): Promise<void> {
  await api.delete<null>(`/chat/threads/${encodeURIComponent(threadId)}`)
}

export async function getThreadMessages(threadId: string): Promise<ChatMessage[]> {
  const response = await api.get<{ messages: ChatMessage[] }>(
    `/chat/threads/${encodeURIComponent(threadId)}/messages`,
  )
  return response.messages
}

/** The plain text of a message; other part types (e.g. step-start) carry no text. */
export function messageText(message: ChatMessage): string {
  return message.parts
    .map((part) => (part.type === 'text' ? part.text : ''))
    .join('')
}

/** User-facing text for a failed turn: a rejected request, a lost connection or a stream error. */
export function streamErrorText(error: Error): string {
  if (error instanceof ApiError) return errorText(error, STREAM_FAILED)
  // The browser throws a TypeError when the connection drops part-way through.
  if (error instanceof TypeError) return UNREACHABLE_TEXT
  // Anything else came from the backend's own error event, already worded for users.
  return error.message || STREAM_FAILED
}
