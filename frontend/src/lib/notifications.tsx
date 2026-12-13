import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { API_URL, api, refreshAccess, tokens } from './api'
import { useAuth } from './auth'
import type { Notification } from './types'

interface NotificationsState {
  items: Notification[]
  unread: number
  /** Goes up by one for every new notification, so pages can reload their data. */
  version: number
  /** The most recent notification that arrived live. */
  latest: Notification | null
  refresh: () => Promise<void>
  markRead: (opts?: { ids?: number[]; case?: number }) => Promise<void>
}

const NotificationsContext = createContext<NotificationsState | null>(null)

interface Feed {
  unread_count: number
  results: Notification[]
}

/** Where clicking a notification takes you. */
export function notificationLink(n: Notification) {
  if (!n.case) return '/dashboard'
  if (n.kind === 'message' && n.message) return `/messages/${n.case}?message=${n.message}`
  if (n.kind === 'review') return `/cases/${n.case}/review`
  return `/messages/${n.case}`
}

/**
 * The signed-in user's notifications: loaded once, then kept live over one
 * server-sent events stream (`notification` and `unread` events).
 */
export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [items, setItems] = useState<Notification[]>([])
  const [unread, setUnread] = useState(0)
  const [version, setVersion] = useState(0)
  const [latest, setLatest] = useState<Notification | null>(null)
  const lastId = useRef(0)

  const refresh = useCallback(async () => {
    const feed = await api<Feed>('notifications/')
    setItems(feed.results)
    setUnread(feed.unread_count)
    lastId.current = Math.max(lastId.current, feed.results[0]?.id ?? 0)
  }, [])

  useEffect(() => {
    if (!user) {
      setItems([])
      setUnread(0)
      lastId.current = 0
      return
    }
    let source: EventSource | null = null
    let stopped = false
    let retry: ReturnType<typeof setTimeout>

    function open() {
      if (stopped || !tokens.access) return
      const url = `${API_URL}/notifications/stream/?token=${encodeURIComponent(tokens.access)}&after=${lastId.current}`
      source = new EventSource(url)
      source.addEventListener('notification', (e) => {
        const n: Notification = JSON.parse((e as MessageEvent).data)
        lastId.current = Math.max(lastId.current, n.id)
        setItems((prev) => {
          // A new message notification replaces the older unread one for the same case.
          const rest = prev.filter(
            (x) => x.id !== n.id && !(n.kind === 'message' && x.kind === 'message' && x.case === n.case && !x.read_at),
          )
          return [n, ...rest].slice(0, 30)
        })
        setLatest(n)
        setVersion((v) => v + 1)
      })
      source.addEventListener('unread', (e) => {
        setUnread(JSON.parse((e as MessageEvent).data).unread_count)
      })
      source.onerror = () => {
        if (source?.readyState === EventSource.CLOSED) {
          source.close()
          retry = setTimeout(() => refreshAccess().then(open), 3000)
        }
      }
    }

    refresh()
      .catch(() => {})
      .finally(open)

    return () => {
      stopped = true
      clearTimeout(retry)
      source?.close()
    }
  }, [user, refresh])

  const markRead = useCallback(async (opts: { ids?: number[]; case?: number } = {}) => {
    const now = new Date().toISOString()
    setItems((prev) =>
      prev.map((x) =>
        x.read_at || (opts.ids && !opts.ids.includes(x.id)) || (opts.case && x.case !== opts.case) ? x : { ...x, read_at: now },
      ),
    )
    try {
      const res = await api<{ unread_count: number }>('notifications/read/', { method: 'POST', body: opts })
      setUnread(res.unread_count)
    } catch {
      // The next stream update corrects the count.
    }
  }, [])

  return (
    <NotificationsContext.Provider value={{ items, unread, version, latest, refresh, markRead }}>
      {children}
    </NotificationsContext.Provider>
  )
}

export function useNotifications() {
  const ctx = useContext(NotificationsContext)
  if (!ctx) throw new Error('useNotifications must be used inside NotificationsProvider')
  return ctx
}

/** Call `reload` whenever a new notification arrives (skips the first render). */
export function useReloadOnNotification(reload: () => void) {
  const { version } = useNotifications()
  const first = useRef(version)
  const fn = useRef(reload)
  useEffect(() => {
    fn.current = reload
  })
  useEffect(() => {
    if (version !== first.current) fn.current()
  }, [version])
}
