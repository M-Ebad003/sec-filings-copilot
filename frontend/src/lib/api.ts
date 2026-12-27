import { request, type RequestOptions } from '@/lib/http'
import { supabase } from '@/lib/supabase'

type CallOptions = Pick<RequestOptions, 'timeoutMs'>

// getSession refreshes an expired token first, so every call sends a valid one.
export async function getAccessToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

async function withAuth<T>(path: string, options: RequestOptions): Promise<T> {
  return request<T>(path, { ...options, accessToken: await getAccessToken() })
}

/** Calls the backend as the signed-in user. Use this instead of fetch in components. */
export const api = {
  get: <T>(path: string, options?: CallOptions) => withAuth<T>(path, { ...options, method: 'GET' }),
  post: <T>(path: string, body?: unknown, options?: CallOptions) =>
    withAuth<T>(path, { ...options, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, options?: CallOptions) =>
    withAuth<T>(path, { ...options, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, options?: CallOptions) =>
    withAuth<T>(path, { ...options, method: 'PATCH', body }),
  delete: <T>(path: string, options?: CallOptions) =>
    withAuth<T>(path, { ...options, method: 'DELETE' }),
}
