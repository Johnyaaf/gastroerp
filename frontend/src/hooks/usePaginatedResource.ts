import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '@/api/client'
import type { Page } from '@/api/types'
import { toLimitOffset } from '@/lib/pagination'

interface PaginatedResourceState<T> {
  items: T[]
  total: number
  loading: boolean
  /** null si nunca hubo error; 'forbidden' si fue 403 (el usuario no tiene el permiso, no es una falla real). */
  error: 'forbidden' | 'failed' | null
}

export interface UsePaginatedResourceResult<T> extends PaginatedResourceState<T> {
  page: number
  pageSize: number
  onPageChange: (page: number) => void
  /** Repite el fetch de la página actual — usarlo tras crear/editar/(des)activar una fila, o para "reintentar" en un error. */
  reload: () => void
}

const DEFAULT_PAGE_SIZE = 50

/**
 * Fetching paginado server-side real: mantiene el estado de página y traduce
 * a `limit`/`offset` (vía `toLimitOffset`) en cada request. Expone
 * exactamente lo que el prop `pagination` de `DataTable` necesita
 * (`page`/`pageSize`/`totalItems`/`onPageChange`), para no duplicar ese
 * mapeo en cada pantalla que pagine contra un endpoint real.
 */
export function usePaginatedResource<T>(
  fetcher: (params: { limit: number; offset: number }) => Promise<Page<T>>,
  options: { enabled: boolean; pageSize?: number },
): UsePaginatedResourceResult<T> {
  const { enabled, pageSize = DEFAULT_PAGE_SIZE } = options
  const [page, setPage] = useState(1)
  const [reloadToken, setReloadToken] = useState(0)
  const [state, setState] = useState<PaginatedResourceState<T>>({
    items: [],
    total: 0,
    loading: enabled,
    error: null,
  })

  useEffect(() => {
    if (!enabled) {
      setState({ items: [], total: 0, loading: false, error: null })
      return
    }

    let cancelled = false
    setState((prev) => ({ ...prev, loading: true, error: null }))

    const { limit, offset } = toLimitOffset(page, pageSize)
    fetcher({ limit, offset })
      .then((result) => {
        if (!cancelled) setState({ items: result.items, total: result.total, loading: false, error: null })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        const isForbidden = error instanceof ApiError && error.status === 403
        setState({ items: [], total: 0, loading: false, error: isForbidden ? 'forbidden' : 'failed' })
      })

    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, page, pageSize, reloadToken])

  const onPageChange = useCallback((nextPage: number) => {
    setPage(Math.max(1, nextPage))
  }, [])

  const reload = useCallback(() => setReloadToken((token) => token + 1), [])

  return { ...state, page, pageSize, onPageChange, reload }
}
