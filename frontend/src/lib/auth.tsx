import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, tokens } from './api'
import type { User } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  /** Store tokens from OTP verification and set the user. */
  signIn: (access: string, refresh: string, user: User, remember?: boolean) => void
  signOut: () => Promise<void>
  reload: () => Promise<void>
  setUser: (user: User) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const reload = useCallback(async () => {
    if (!tokens.access && !tokens.refresh) {
      setUser(null)
      return
    }
    try {
      setUser(await api<User>('me/'))
    } catch {
      tokens.clear()
      setUser(null)
    }
  }, [])

  useEffect(() => {
    reload().finally(() => setLoading(false))
  }, [reload])

  const signIn = useCallback((access: string, refresh: string, u: User, remember = true) => {
    tokens.set(access, refresh, remember)
    setUser(u)
  }, [])

  const signOut = useCallback(async () => {
    const refresh = tokens.refresh
    if (refresh) {
      try {
        await api('auth/logout/', { method: 'POST', body: { refresh } })
      } catch {
        // Token may already be expired; sign out locally anyway.
      }
    }
    tokens.clear()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, signIn, signOut, reload, setUser }}>{children}</AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
