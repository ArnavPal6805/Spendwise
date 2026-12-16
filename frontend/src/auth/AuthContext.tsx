import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, refreshSession, setUnauthorizedHandler, tokenStore } from '../lib/api'
import { formatMoney, type MoneyOptions } from '../lib/format'
import type { User } from '../lib/types'

type AuthState = {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (payload: { email: string; password: string; name: string; currency: string }) => Promise<void>
  logout: () => void
  setUser: (user: User) => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const queryClient = useQueryClient()

  const clearSession = useCallback(() => {
    tokenStore.clear()
    setUser(null)
    queryClient.clear()
  }, [queryClient])

  const logout = useCallback(() => {
    void api.post('/auth/logout').catch(() => undefined)  // revoke the refresh cookie server-side
    clearSession()
  }, [clearSession])

  useEffect(() => {
    setUnauthorizedHandler(clearSession)
    localStorage.removeItem('spendwise.token')  // tokens from older versions
    // Restore the session from the httpOnly refresh cookie, if there is one.
    refreshSession().then(session => setUser(session?.user ?? null)).finally(() => setLoading(false))
  }, [clearSession])

  const login = useCallback(async (email: string, password: string) => {
    const result = await api.post<{ access_token: string; user: User }>('/auth/login', { email, password })
    tokenStore.set(result.access_token)
    setUser(result.user)
  }, [])

  const register = useCallback(async (payload: { email: string; password: string; name: string; currency: string }) => {
    const result = await api.post<{ access_token: string; user: User }>('/auth/register', payload)
    tokenStore.set(result.access_token)
    setUser(result.user)
  }, [])

  const value = useMemo(() => ({ user, loading, login, register, logout, setUser }), [user, loading, login, register, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

/** Money formatter bound to the signed-in user's currency and locale. */
export function useMoney() {
  const { user } = useAuth()
  const base: MoneyOptions = { currency: user?.currency ?? 'INR', locale: user?.locale ?? 'en-IN' }
  return useMemo(() => {
    const fmt = (value: number, extra: Partial<MoneyOptions> = {}) => formatMoney(value, { ...base, ...extra })
    return Object.assign(fmt, { locale: base.locale, currency: base.currency })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base.currency, base.locale])
}
