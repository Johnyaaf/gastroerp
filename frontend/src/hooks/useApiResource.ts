import { useEffect, useState } from 'react'
import { ApiError } from '@/api/client'

interface ApiResourceState<T> {
  data: T | null
  loading: boolean
  /** null si nunca hubo error; 'forbidden' si fue 403 (el usuario no tiene el permiso, no es una falla real). */
  error: 'forbidden' | 'failed' | null
}

/**
 * Hook mínimo de fetching para el Dashboard. No pretende ser una capa de
 * cache general (para eso, en un incremento posterior conviene evaluar
 * TanStack Query) — solo evita repetir el mismo patrón loading/error en
 * cada tarjeta del Dashboard.
 */
export function useApiResource<T>(fetcher: () => Promise<T>, enabled: boolean): ApiResourceState<T> {
  const [state, setState] = useState<ApiResourceState<T>>({ data: null, loading: enabled, error: null })

  useEffect(() => {
    if (!enabled) {
      setState({ data: null, loading: false, error: null })
      return
    }

    let cancelled = false
    setState((prev) => ({ ...prev, loading: true, error: null }))

    fetcher()
      .then((data) => {
        if (!cancelled) setState({ data, loading: false, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const isForbidden = error instanceof ApiError && error.status === 403
        setState({ data: null, loading: false, error: isForbidden ? 'forbidden' : 'failed' })
      })

    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled])

  return state
}
