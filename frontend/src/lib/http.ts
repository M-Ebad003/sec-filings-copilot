import { env } from '@/lib/env'

const DEFAULT_TIMEOUT_MS = 30_000
const UNAUTHORIZED = 401

export const UNREACHABLE_TEXT = 'Cannot reach the server. Check your connection and try again.'

type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export type RequestOptions = {
  method?: HttpMethod
  body?: unknown
  accessToken?: string | null
  timeoutMs?: number
}

/** Every failed call becomes this, so screens handle one error type. */
export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown
  // True when the server was never reached (offline, CORS, timeout): status is 0 then.
  readonly isNetworkError: boolean

  constructor(message: string, status: number, detail: unknown = null, isNetworkError = false) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.isNetworkError = isNetworkError
  }
}

/** User-facing text for a failed call, so every screen words errors the same way. */
export function errorText(error: unknown, fallback: string): string {
  if (!(error instanceof ApiError)) return fallback
  if (error.isNetworkError) return UNREACHABLE_TEXT
  if (error.status === UNAUTHORIZED) return 'Your session has expired. Sign out, then sign in again.'
  return error.message
}

export async function readBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

// FastAPI errors look like {"detail": "..."}; use that text when it's there.
function messageFrom(body: unknown, fallback: string): string {
  if (typeof body === 'string' && body.trim()) return body
  if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') {
    return body.detail
  }
  return fallback
}

export function responseError(response: Response, body: unknown): ApiError {
  return new ApiError(messageFrom(body, response.statusText), response.status, body)
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, accessToken, timeoutMs = DEFAULT_TIMEOUT_MS } = options

  const headers = new Headers()
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  if (body !== undefined) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    // fetch only throws when no response arrived at all.
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError'
    throw new ApiError(timedOut ? 'Request timed out' : 'Network error', 0, null, true)
  }

  const data = await readBody(response)
  if (!response.ok) throw responseError(response, data)
  return data as T
}
