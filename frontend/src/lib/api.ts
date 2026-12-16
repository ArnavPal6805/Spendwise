/** Thin fetch wrapper: base URL from env, bearer token, JSON handling, typed errors and silent token refresh.
 *
 * Auth model: the short-lived access token lives only in memory (never localStorage, so an XSS
 * payload can't steal a long-lived credential). The refresh token is an httpOnly cookie that the
 * browser sends to /api/auth/* only; on a 401 we refresh once and retry the request. */

export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || '/api'

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

let accessToken: string | null = null
export const tokenStore = {
  get: () => accessToken,
  set: (token: string) => { accessToken = token },
  clear: () => { accessToken = null },
}

type Session = { access_token: string; user: import('./types').User }
let refreshing: Promise<Session | null> | null = null

/** Exchange the refresh cookie for a new access token. Concurrent callers share one request. */
export function refreshSession(): Promise<Session | null> {
  refreshing ??= fetch(`${API_BASE}/auth/refresh`, { method: 'POST', credentials: 'include' })
    .then(async r => {
      if (!r.ok) return null
      const session = (await r.json()) as Session
      tokenStore.set(session.access_token)
      return session
    })
    .catch(() => null)
    .finally(() => { refreshing = null })
  return refreshing
}

let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

type Query = Record<string, string | number | boolean | null | undefined>

export function buildQuery(params?: Query): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

function errorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map(d => (d && typeof d === 'object' && 'msg' in d ? String(d.msg) : String(d))).join('; ')
    }
  }
  return fallback
}

async function request<T>(method: string, path: string, options: { body?: unknown; query?: Query; form?: FormData } = {}, retried = false): Promise<T> {
  const headers: Record<string, string> = {}
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (options.form) body = options.form
  else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}${buildQuery(options.query)}`, { method, headers, body, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'Cannot reach the SpendWise API. Check that the backend is running.')
  }
  if (response.status === 401 && token && !retried) {
    if (await refreshSession()) return request<T>(method, path, options, true)
    onUnauthorized()
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, errorMessage(data, `Request failed (${response.status})`))
  return data as T
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>('GET', path, { query }),
  post: <T>(path: string, body?: unknown, query?: Query) => request<T>('POST', path, { body, query }),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),
  del: <T = void>(path: string) => request<T>('DELETE', path),
  upload: <T>(path: string, form: FormData) => request<T>('POST', path, { form }),
  /** Authenticated file download (a plain link cannot send the bearer token). */
  async download(path: string, query: Query, fallbackName: string) {
    const get = () => fetch(`${API_BASE}${path}${buildQuery(query)}`, { headers: { Authorization: `Bearer ${tokenStore.get() ?? ''}` } })
    let response = await get()
    if (response.status === 401 && (await refreshSession())) response = await get()
    if (!response.ok) throw new ApiError(response.status, 'Download failed')
    const name = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? fallbackName
    const url = URL.createObjectURL(await response.blob())
    const link = Object.assign(document.createElement('a'), { href: url, download: name })
    link.click()
    URL.revokeObjectURL(url)
  },
}
