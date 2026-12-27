import { DefaultChatTransport } from 'ai'
import { useMemo } from 'react'

import { getAccessToken } from '@/lib/api'
import type { ChatMessage } from '@/lib/chat'
import { env } from '@/lib/env'
import { readBody, responseError } from '@/lib/http'

// Same error type as every other call; the SDK's own error drops the status code.
async function fetchStream(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const response = await fetch(input, init)
  if (!response.ok) throw responseError(response, await readBody(response))
  return response
}

/** Streams replies for one thread from POST /chat/stream as the signed-in user. */
export function useChatTransport(threadId: string) {
  // useChat keeps the transport it first sees, so build exactly one per thread.
  return useMemo(
    () =>
      new DefaultChatTransport<ChatMessage>({
        api: `${env.apiBaseUrl}/chat/stream`,
        fetch: fetchStream,
        // Resolved per request, so a refreshed token is always the one sent.
        headers: async (): Promise<Record<string, string>> => {
          const token = await getAccessToken()
          return token ? { Authorization: `Bearer ${token}` } : {}
        },
        prepareSendMessagesRequest: ({ messages }) => ({ body: { threadId, messages } }),
      }),
    [threadId],
  )
}
