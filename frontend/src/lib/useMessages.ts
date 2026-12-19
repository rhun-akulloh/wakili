import { useCallback, useEffect, useRef, useState } from 'react'
import { API_URL, api, refreshAccess, tokens } from './api'
import type { Message } from './types'

/**
 * Message history plus live updates over server-sent events.
 * EventSource can't send headers, so the access token goes in ?token=.
 * When the token expires the stream fails; we refresh and reopen from the last id seen.
 */
export function useMessages(caseId: number, enabled: boolean) {
  const [messages, setMessages] = useState<Message[]>([])
  const [connected, setConnected] = useState(false)
  const lastId = useRef(0)

  const add = useCallback((incoming: Message[]) => {
    setMessages((prev) => {
      const seen = new Set(prev.map((m) => m.id))
      const merged = [...prev, ...incoming.filter((m) => !seen.has(m.id))].sort((a, b) => a.id - b.id)
      lastId.current = merged.at(-1)?.id ?? lastId.current
      return merged
    })
  }, [])

  useEffect(() => {
    if (!enabled) return
    let source: EventSource | null = null
    let stopped = false
    let retry: ReturnType<typeof setTimeout>

    function open() {
      if (stopped || !tokens.access) return
      const url = `${API_URL}/cases/${caseId}/messages/stream/?token=${encodeURIComponent(tokens.access)}&after=${lastId.current}`
      source = new EventSource(url)
      source.onopen = () => setConnected(true)
      source.addEventListener('message', (e) => add([JSON.parse((e as MessageEvent).data)]))
      source.onerror = () => {
        setConnected(false)
        // A closed stream means the server refused it (usually an expired token).
        if (source?.readyState === EventSource.CLOSED) {
          source.close()
          retry = setTimeout(() => refreshAccess().then(open), 2000)
        }
      }
    }

    api<Message[]>(`cases/${caseId}/messages/`)
      .then((history) => {
        add(history)
        open()
      })
      .catch(() => open())

    return () => {
      stopped = true
      clearTimeout(retry)
      source?.close()
    }
  }, [caseId, enabled, add])

  /** Send text, optionally with a new file from the device or one already in Documents. */
  const send = useCallback(
    async (body: string, attachment?: File | { documentId: number }) => {
      let payload: Record<string, unknown> | FormData = { body }
      if (attachment instanceof File) {
        payload = new FormData()
        payload.append('body', body)
        payload.append('file', attachment)
      } else if (attachment) {
        payload = { body, document_id: attachment.documentId }
      }
      const m = await api<Message>(`cases/${caseId}/messages/`, { method: 'POST', body: payload })
      add([m])
    },
    [caseId, add],
  )

  const markRead = useCallback(() => {
    api(`cases/${caseId}/messages/read/`, { method: 'POST' }).catch(() => {})
  }, [caseId])

  return { messages, connected, send, markRead }
}
