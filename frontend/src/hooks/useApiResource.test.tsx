import { renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { useApiResource } from './useApiResource'

describe('useApiResource', () => {
  it('carga los datos y expone loading/data correctamente', async () => {
    const fetcher = vi.fn().mockResolvedValue({ id: '1' })
    const { result } = renderHook(() => useApiResource(fetcher, true))

    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.data).toEqual({ id: '1' })
    expect(result.current.error).toBeNull()
  })

  it('marca error "forbidden" en un 403 y "failed" en cualquier otro fallo', async () => {
    const forbiddenFetcher = vi.fn().mockRejectedValue(new ApiError(403, null))
    const { result: forbidden } = renderHook(() => useApiResource(forbiddenFetcher, true))
    await waitFor(() => expect(forbidden.current.error).toBe('forbidden'))

    const failedFetcher = vi.fn().mockRejectedValue(new Error('network down'))
    const { result: failed } = renderHook(() => useApiResource(failedFetcher, true))
    await waitFor(() => expect(failed.current.error).toBe('failed'))
  })

  it('reload() repite el fetch (para reintentar tras un error, o refrescar tras una escritura)', async () => {
    const fetcher = vi.fn().mockRejectedValueOnce(new Error('network down')).mockResolvedValueOnce({ id: '1' })
    const { result } = renderHook(() => useApiResource(fetcher, true))

    await waitFor(() => expect(result.current.error).toBe('failed'))
    expect(fetcher).toHaveBeenCalledTimes(1)

    result.current.reload()

    await waitFor(() => expect(result.current.data).toEqual({ id: '1' }))
    expect(result.current.error).toBeNull()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('enabled=false no llama al fetcher y limpia el estado', async () => {
    const fetcher = vi.fn().mockResolvedValue({ id: '1' })
    const { result } = renderHook(() => useApiResource(fetcher, false))

    expect(result.current.loading).toBe(false)
    expect(result.current.data).toBeNull()
    expect(fetcher).not.toHaveBeenCalled()
  })
})
