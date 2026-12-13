import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { notificationLink, useNotifications } from '../lib/notifications'
import type { Notification } from '../lib/types'
import Icon from './Icon'
import { Avatar } from './ui'

function timeAgo(iso: string) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'Just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  if (s < 7 * 86400) return `${Math.floor(s / 86400)} d ago`
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}

export default function NotificationBell({ dark = false }: { dark?: boolean }) {
  const { items, unread, refresh, markRead } = useNotifications()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    if (!open) return
    refresh().catch(() => {})
    const onClick = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onClick)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onClick)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, refresh])

  function go(n: Notification) {
    setOpen(false)
    if (!n.read_at) markRead({ ids: [n.id] })
    navigate(notificationLink(n))
  }

  return (
    <div className={`notif ${dark ? 'notif-dark' : ''}`} ref={box}>
      <button
        className="notif-button"
        onClick={() => setOpen(!open)}
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
      >
        <Icon name="bell" size={20} />
        {unread > 0 && <span className="notif-badge">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="menu">
          <div className="notif-head">
            <b>Notifications</b>
            {unread > 0 && (
              <button className="text-button" onClick={() => markRead()}>Mark all as read</button>
            )}
          </div>
          {items.length === 0 ? (
            <div className="notif-empty">You're all caught up.</div>
          ) : (
            <ul>
              {items.map((n) => (
                <li key={n.id}>
                  <button className={`notif-item ${n.read_at ? '' : 'is-unread'}`} onClick={() => go(n)} role="menuitem">
                    {n.actor ? <Avatar person={n.actor} /> : <span className="contact-avatar"><Icon name="bell" /></span>}
                    <span className="notif-copy">
                      <span className="notif-title">{n.title}</span>
                      {n.preview && <span className="notif-preview">{n.preview}</span>}
                      <span className="notif-time">{timeAgo(n.created_at)}</span>
                    </span>
                    {!n.read_at && <span className="notif-dot" aria-label="Unread" />}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
