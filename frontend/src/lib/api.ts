// Small fetch wrapper for the Django API. Base URL comes from VITE_API_URL.

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/$/, '')

const ACCESS_KEY = 'wakili.access'
const REFRESH_KEY = 'wakili.refresh'

// "Keep me signed in" keeps tokens in localStorage; otherwise they last for the browser session.
function store(): Storage {
  return localStorage.getItem(REFRESH_KEY) ? localStorage : sessionStorage
}

export const tokens = {
  get access() {
    return store().getItem(ACCESS_KEY)
  },
  get refresh() {
    return store().getItem(REFRESH_KEY)
  },
  set(access: string, refresh?: string, remember?: boolean) {
    let s = store()
    if (remember !== undefined) {
      tokens.clear()
      s = remember ? localStorage : sessionStorage
    }
    s.setItem(ACCESS_KEY, access)
    if (refresh) s.setItem(REFRESH_KEY, refresh)
  },
  clear() {
    for (const s of [localStorage, sessionStorage]) {
      s.removeItem(ACCESS_KEY)
      s.removeItem(REFRESH_KEY)
    }
  },
}

export class ApiError extends Error {
  status: number
  data: unknown

  constructor(status: number, data: unknown) {
    super(errorText(data) || `Request failed (${status})`)
    this.status = status
    this.data = data
  }

  /** Field errors from DRF, e.g. { email: ["..."] }. */
  get fields(): Record<string, string> {
    const out: Record<string, string> = {}
    if (this.data && typeof this.data === 'object') {
      for (const [k, v] of Object.entries(this.data as Record<string, unknown>)) {
        if (k === 'detail') continue
        out[k] = Array.isArray(v) ? v.join(' ') : String(v)
      }
    }
    return out
  }
}

function errorText(data: unknown): string {
  if (!data) return ''
  if (typeof data === 'string') return data
  if (typeof data === 'object') {
    const d = data as Record<string, unknown>
    if (typeof d.detail === 'string') return d.detail
    const first = Object.values(d)[0]
    if (Array.isArray(first)) return String(first[0])
    if (typeof first === 'string') return first
  }
  return ''
}

let refreshing: Promise<boolean> | null = null

export function refreshAccess(): Promise<boolean> {
  if (!tokens.refresh) return Promise.resolve(false)
  if (!refreshing) {
    refreshing = fetch(`${API_URL}/auth/token/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: tokens.refresh }),
    })
      .then(async (res) => {
        if (!res.ok) {
          tokens.clear()
          return false
        }
        const data = await res.json()
        tokens.set(data.access, data.refresh)
        return true
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

type Body = Record<string, unknown> | FormData | undefined

export async function api<T = unknown>(
  path: string,
  options: { method?: string; body?: Body; auth?: boolean } = {},
  retried = false,
): Promise<T> {
  const { method = 'GET', body, auth = true } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body && !(body instanceof FormData)) headers['Content-Type'] = 'application/json'
  if (auth && tokens.access) headers.Authorization = `Bearer ${tokens.access}`

  const res = await fetch(path.startsWith('http') ? path : `${API_URL}/${path.replace(/^\//, '')}`, {
    method,
    headers,
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  })

  if (res.status === 401 && auth && !retried && tokens.refresh) {
    if (await refreshAccess()) return api<T>(path, options, true)
  }

  const text = await res.text()
  const data = text ? safeJson(text) : null
  if (!res.ok) throw new ApiError(res.status, data)
  return data as T
}

function safeJson(text: string) {
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

/** Absolute URL for media returned by the API (photos may be relative in dev). */
export function mediaUrl(path: string | null | undefined) {
  if (!path) return null
  if (/^https?:\/\//.test(path)) return path
  return new URL(path, API_URL).toString()
}
