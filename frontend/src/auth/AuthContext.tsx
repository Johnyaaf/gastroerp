import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { getMe, login as loginRequest, logoutRequest, refreshAccessToken } from '@/api/auth'
import { ApiError, setUnauthorizedHandler } from '@/api/client'
import { setAccessToken } from '@/api/tokenStore'
import { getStoredRefreshToken, setStoredRefreshToken } from './refreshTokenStorage'
import type { MeResponse } from '@/api/types'

type AuthStatus = 'initializing' | 'authenticated' | 'unauthenticated'

interface AuthContextValue {
  status: AuthStatus
  me: MeResponse | null
  isAuthenticated: boolean
  /** true si el usuario tiene el permiso exacto (resuelto server-side en /auth/me). */
  hasPermission: (code: string) => boolean
  /** true si el usuario tiene AL MENOS UNO de los permisos dados (OR) — ej.
   * el modo POS, visible con orders.create O orders.view. Un string único
   * se comporta igual que hasPermission. */
  hasAnyPermission: (codes: string | string[]) => boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Vuelve a pedir /auth/me (ej. después de que un ADMIN cambia mi rol). */
  refreshMe: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('initializing')
  const [me, setMe] = useState<MeResponse | null>(null)
  const refreshInFlightRef = useRef<Promise<boolean> | null>(null)

  const clearSession = useCallback(() => {
    setAccessToken(null)
    setStoredRefreshToken(null)
    setMe(null)
    setStatus('unauthenticated')
  }, [])

  const doRefresh = useCallback((): Promise<boolean> => {
    if (refreshInFlightRef.current) return refreshInFlightRef.current

    const attempt = (async () => {
      const stored = getStoredRefreshToken()
      if (!stored) return false
      try {
        const tokens = await refreshAccessToken(stored)
        setAccessToken(tokens.access_token)
        setStoredRefreshToken(tokens.refresh_token)
        return true
      } catch {
        clearSession()
        return false
      }
    })()

    refreshInFlightRef.current = attempt
    void attempt.finally(() => {
      refreshInFlightRef.current = null
    })
    return attempt
  }, [clearSession])

  const loadMe = useCallback(async (): Promise<boolean> => {
    try {
      const result = await getMe()
      setMe(result)
      setStatus('authenticated')
      return true
    } catch {
      clearSession()
      return false
    }
  }, [clearSession])

  // Registra el handler de 401 una sola vez: el cliente HTTP no sabe cómo
  // refrescar, solo que puede pedirlo.
  useEffect(() => {
    setUnauthorizedHandler(doRefresh)
    return () => setUnauthorizedHandler(null)
  }, [doRefresh])

  // Al montar la app: si hay refresh token guardado, canjearlo por un
  // access token nuevo ANTES de mostrar cualquier pantalla protegida.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      const stored = getStoredRefreshToken()
      if (!stored) {
        if (!cancelled) setStatus('unauthenticated')
        return
      }
      const refreshed = await doRefresh()
      if (cancelled) return
      if (refreshed) {
        await loadMe()
      } else {
        setStatus('unauthenticated')
      }
    })()
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await loginRequest(email, password)
      setAccessToken(tokens.access_token)
      setStoredRefreshToken(tokens.refresh_token)
      const ok = await loadMe()
      if (!ok) {
        throw new ApiError(401, null, 'No se pudo cargar la sesión después de iniciar sesión')
      }
    },
    [loadMe],
  )

  const logout = useCallback(async () => {
    const stored = getStoredRefreshToken()
    if (stored) {
      try {
        await logoutRequest(stored)
      } catch {
        // Best-effort: si el backend no responde igual cerramos localmente.
      }
    }
    clearSession()
  }, [clearSession])

  const refreshMe = useCallback(async () => {
    await loadMe()
  }, [loadMe])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      me,
      isAuthenticated: status === 'authenticated',
      hasPermission: (code: string) => me?.permissions.includes(code) ?? false,
      hasAnyPermission: (codes: string | string[]) => {
        const list = Array.isArray(codes) ? codes : [codes]
        return list.some((code) => me?.permissions.includes(code) ?? false)
      },
      login,
      logout,
      refreshMe,
    }),
    [status, me, login, logout, refreshMe],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de <AuthProvider>')
  return ctx
}
