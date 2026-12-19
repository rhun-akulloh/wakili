import { Navigate } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from '../lib/auth'

/** Pages for signed-out visitors only, such as the landing page. Signed-in users go to their dashboard. */
export default function GuestOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="loading">Loading…</div>
  if (user) return <Navigate to="/dashboard" replace />
  return <>{children}</>
}
