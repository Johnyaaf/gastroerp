import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '@/api/client'

interface ApiResourceState<T> {
  data: T | null
  loading: boolean
  /** null si nunca hubo error; 'forbidden' si fue 403 (el usuario no tiene el permiso, no es una falla real). */
  error: 'forbidden' | 'failed' | null
}

export interface UseApiResourceResult<T> extends ApiResourceState<T> {
  /** Repite el fetch actual, por ejemplo tras un error de carga. */
  reload: () => void
}

/**
 * Hook mínimo de fetching compartido por toda pantalla que necesite cargar
 * un único recurso con loading/error/reintento (Dashboard, Empresa, y la
 * matriz de permisos de Roles). No pretende ser una capa de cache general
 * (para eso, en un incremento posterior conviene evaluar TanStack Query).
 *
 * `deps` es opcional: además de `reload()`, permite refetchear cuando algo
 * externo al fetcher cambia (ej. Roles y permisos: el mismo hook debe volver
 * a pedir datos cuando cambia el rol seleccionado, no solo cuando el caller
 * pide un reintento).
 */
export function useApiResource<T>(
  fetcher: () => Promise<T>,
  enabled: boolean,
  deps: unknown[] = [],
): UseApiResourceResult<T> {
  const [reloadToken, setReloadToken] = useState(0)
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
  }, [enabled, reloadToken, ...deps])

  const reload = useCallback(() => setReloadToken((token) => token + 1), [])

  return { ...state, reload }
}
