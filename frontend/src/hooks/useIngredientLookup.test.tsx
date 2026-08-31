import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { IngredientResponse, Page } from '@/api/types'
import { useIngredientLookup } from './useIngredientLookup'

const mockListIngredients = vi.hoisted(() => vi.fn())
vi.mock('@/api/resources', () => ({ listIngredients: mockListIngredients }))

const HARINA: IngredientResponse = {
  id: 'ing-1',
  company_id: 'c1',
  nombre: 'Harina',
  unit_of_measure_id: 'uom-1',
  activo: true,
}
const AZUCAR: IngredientResponse = {
  id: 'ing-2',
  company_id: 'c1',
  nombre: 'Azúcar',
  unit_of_measure_id: 'uom-1',
  activo: true,
}

describe('useIngredientLookup', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('carga los ingredientes y arma el mapa id -> nombre', async () => {
    const body: Page<IngredientResponse> = { items: [HARINA, AZUCAR], total: 2 }
    mockListIngredients.mockResolvedValue(body)

    const { result } = renderHook(() => useIngredientLookup())

    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.ingredients).toHaveLength(2)
    expect(result.current.ingredientNameById.get('ing-1')).toBe('Harina')
    expect(result.current.ingredientNameById.get('ing-2')).toBe('Azúcar')
    expect(result.current.ingredientNameById.get('inexistente')).toBeUndefined()
    expect(result.current.error).toBeNull()
    expect(mockListIngredients).toHaveBeenCalledWith({ limit: 200 })
  })

  it('sin ingredientes: mapa vacío, sin error', async () => {
    mockListIngredients.mockResolvedValue({ items: [], total: 0 })

    const { result } = renderHook(() => useIngredientLookup())
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.ingredients).toEqual([])
    expect(result.current.ingredientNameById.size).toBe(0)
  })

  it('sin ingredients.view (403): expone error "forbidden", sin romper', async () => {
    const { ApiError } = await import('@/api/client')
    mockListIngredients.mockRejectedValue(new ApiError(403, 'No tiene permiso', 'No tiene permiso'))

    const { result } = renderHook(() => useIngredientLookup())
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.error).toBe('forbidden')
    expect(result.current.ingredientNameById.size).toBe(0)
  })
})
