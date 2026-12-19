import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import Icon from './Icon'
import NotificationBell from './NotificationBell'
import { Logo } from './ui'

/** The public top bar. Always navy, so every public page looks the same. */
export default function Header() {
  const [open, setOpen] = useState(false)
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  return (
    <header className="site-header header-dark">
      <div className="header-inner">
        <Logo />
        <button className="mobile-menu" onClick={() => setOpen(!open)} aria-label="Toggle navigation">
          <Icon name="menu" />
        </button>
        <nav className={open ? 'nav-open' : ''} onClick={() => setOpen(false)}>
          <NavLink to="/lawyers">Find a lawyer</NavLink>
          {!user && <Link to="/#how">How it works</Link>}
          {user ? (
            <>
              <NavLink to="/dashboard">Dashboard</NavLink>
            </>
          ) : (
            <NavLink to="/register?role=lawyer">For advocates</NavLink>
          )}
        </nav>
        <div className="header-actions">
          {user ? (
            <>
              <button className="text-button" onClick={() => signOut().then(() => navigate('/'))}>Sign out</button>
              <Link className="button button-gold button-small" to="/dashboard">My dashboard</Link>
            </>
          ) : (
            <>
              <Link className="text-button" to="/signin">Sign in</Link>
              <Link className="button button-gold button-small" to="/register">Create account</Link>
            </>
          )}
        </div>
        {user && <NotificationBell />}
      </div>
    </header>
  )
}
