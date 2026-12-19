import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useNotifications } from '../lib/notifications'
import Header from './Header'
import Icon, { type IconName } from './Icon'
import { CountBadge, Logo } from './ui'

type Item = { to: string; label: string; icon: IconName; active: boolean; badge?: number }

/** The left-hand menu every signed-in page shares. */
function Sidebar() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  const lawyer = user?.role === 'lawyer'
  // Conversations with unread messages: one unread message notification is kept per case.
  const { items: notes } = useNotifications()
  const unreadChats = new Set(notes.filter((n) => n.kind === 'message' && !n.read_at).map((n) => n.case)).size
  const tab = pathname === '/dashboard' ? new URLSearchParams(search).get('tab') || 'requests' : null

  const items: Item[] = [
    { to: '/dashboard', label: 'Requests', icon: 'briefcase', active: tab === 'requests' },
    ...(lawyer ? [{ to: '/dashboard?tab=cases', label: 'Cases', icon: 'calendar' as IconName, active: tab === 'cases' }] : []),
    {
      to: '/messages',
      label: 'Messages',
      icon: 'message',
      active: pathname.startsWith('/messages'),
      badge: unreadChats,
    },
    { to: '/documents', label: 'Documents', icon: 'folder', active: pathname.startsWith('/documents') },
    { to: '/dashboard?tab=profile', label: 'Profile', icon: 'user', active: tab === 'profile' },
    { to: '/lawyers', label: 'Find an advocate', icon: 'search', active: pathname.startsWith('/lawyers') },
  ]

  return (
    <aside className="dashboard-sidebar">
      <Logo />
      <div className="side-role">{lawyer ? 'Advocate portal' : 'Client account'}</div>
      <nav>
        {items.map((item) => (
          <Link key={item.label} to={item.to} className={item.active ? 'active' : ''}>
            <Icon name={item.icon} />
            <span className="side-label">
              {item.label}
              <CountBadge count={item.badge ?? 0} />
            </span>
            <Icon name="chevron" size={14} />
          </Link>
        ))}
      </nav>
      <button className="side-logout" onClick={() => signOut().then(() => navigate('/'))}>Sign out</button>
    </aside>
  )
}

/** Signed-in layout: the sidebar on the left, the page on the right. `bare` drops the page padding. */
export function AppShell({ children, bare = false }: { children: ReactNode; bare?: boolean }) {
  return (
    <div className="dashboard-shell">
      <Sidebar />
      <main className={bare ? 'app-page' : 'dashboard-main'}>{children}</main>
    </div>
  )
}

/**
 * For pages anyone can open, such as search and advocate profiles: signed-in users get the
 * app layout, visitors get the public header.
 */
export function PageLayout({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  if (user) return <AppShell bare>{children}</AppShell>
  return (
    <div className="page-shell">
      <Header />
      {children}
    </div>
  )
}
