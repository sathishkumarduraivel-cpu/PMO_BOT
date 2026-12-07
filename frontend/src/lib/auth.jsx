import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'

const AuthCtx = createContext(null)

export function AuthProvider({ children }) {
  const [me, setMe] = useState(null)
  const [loading, setLoading] = useState(!!getToken())

  const refresh = useCallback(async () => {
    if (!getToken()) { setMe(null); setLoading(false); return }
    try { setMe(await api.get('/api/me')) } catch { setMe(null) } finally { setLoading(false) }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const login = async (email, password) => {
    const r = await api.post('/api/auth/login', { email, password })
    setToken(r.token)
    await refresh()
  }
  const logout = () => { setToken(null); setMe(null) }

  /** can('template.manage', pmoId) – mirrors the backend RBAC engine for UI affordances. */
  const can = useCallback((perm, pmoId) => {
    if (!me) return false
    if (me.permissions.global.includes(perm)) return true
    if (pmoId == null) return Object.values(me.permissions.by_pmo).some((ps) => ps.includes(perm))
    return (me.permissions.by_pmo[pmoId] || []).includes(perm)
  }, [me])

  return <AuthCtx.Provider value={{ me, loading, login, logout, can, refresh }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)
