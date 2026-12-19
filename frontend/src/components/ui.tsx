import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { mediaUrl } from '../lib/api'
import { useAuth } from '../lib/auth'
import { initials } from '../lib/format'
import Icon from './Icon'

export function Logo() {
  // Signed-in users stay inside the app: the logo takes them to their dashboard.
  const { user } = useAuth()
  return (
    <Link className="logo" to={user ? '/dashboard' : '/'} aria-label={user ? 'Wakili dashboard' : 'Wakili home'}>
      <span className="logo-mark">W</span>
      <span>Wakili</span>
    </Link>
  )
}

/** A red unread count, like a phone's notification badge. Hidden at 0, "9+" above 9. */
export function CountBadge({ count, className = '' }: { count: number; className?: string }) {
  if (count <= 0) return null
  return (
    <span className={`count-badge ${className}`} aria-label={`${count} unread`}>
      {count > 9 ? '9+' : count}
    </span>
  )
}

export function Verified() {
  return (
    <span className="verified">
      <Icon name="shield" size={13} /> Verified
    </span>
  )
}

export function Rating({ value, reviews }: { value: number | null; reviews: number }) {
  return (
    <span className="rating">
      <Icon name="star" size={14} /> <b>{value ? value.toFixed(1) : 'New'}</b> <span>({reviews})</span>
    </span>
  )
}

export function StarsText({ value }: { value: number }) {
  return <span className="stars-text">{'★'.repeat(value)}{'☆'.repeat(5 - value)}</span>
}

type Person = { first_name: string; last_name: string; photo: string | null }

/** Photo if there is one, otherwise initials. Fills its parent. */
export function Photo({ person, alt = '' }: { person: Person; alt?: string }) {
  const src = mediaUrl(person.photo)
  return src ? <img src={src} alt={alt} /> : <span>{initials(person)}</span>
}

export function Avatar({ person, className = 'contact-avatar' }: { person: Person; className?: string }) {
  return (
    <div className={className}>
      <Photo person={person} />
    </div>
  )
}

export function Alert({ children, tone = 'error' }: { children: ReactNode; tone?: 'error' | 'info' | 'success' }) {
  return <div className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function FieldError({ text }: { text?: string }) {
  return text ? <span className="field-error">{text}</span> : null
}
