import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Page, SupplierResponse } from '@/api/types'
import { useSupplierLookup } from './useSupplierLookup'

const mockListSuppliers = vi.hoisted(() => vi.fn())
vi.mock('@/api/resources', () => ({ listSuppliers: mockListSuppliers }))

const PROVEEDOR_A: SupplierResponse = {
  id: 'sup-1',
  company_id: 'c1',
  nombre: 'Distribuidora Central',
  rut: '12345678-5',
  condiciones_pago: '30 días',
  activo: true,
}
const PROVEEDOR_B: SupplierResponse = {
  id: 'sup-2',
  company_id: 'c1',
  nombre: 'Proveedor Norte',
  rut: '11111111-1',
  condiciones_pago: null,
  activo: true,
}

describe('useSupplierLookup', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('carga los proveedores y arma el mapa id -> nombre', async () => {
    const body: Page<SupplierResponse> = { items: [PROVEEDOR_A, PROVEEDOR_B], total: 2 }
    mockListSuppliers.mockResolvedValue(body)

    const { result } = renderHook(() => useSupplierLookup())

    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.suppliers).toHaveLength(2)
    expect(result.current.supplierNameById.get('sup-1')).toBe('Distribuidora Central')
    expect(result.current.supplierNameById.get('sup-2')).toBe('Proveedor Norte')
    expect(result.current.supplierNameById.get('inexistente')).toBeUndefined()
    expect(result.current.error).toBeNull()
    expect(mockListSuppliers).toHaveBeenCalledWith({ limit: 200 })
  })

  it('sin proveedores: mapa vacío, sin error', async () => {
    mockListSuppliers.mockResolvedValue({ items: [], total: 0 })

    const { result } = renderHook(() => useSupplierLookup())
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.suppliers).toEqual([])
    expect(result.current.supplierNameById.size).toBe(0)
  })

  it('sin suppliers.view (403): expone error "forbidden", sin romper', async () => {
    const { ApiError } = await import('@/api/client')
    mockListSuppliers.mockRejectedValue(new ApiError(403, 'No tiene permiso', 'No tiene permiso'))

    const { result } = renderHook(() => useSupplierLookup())
    await waitFor(() => expect(result.current.loading).toBe(false))

    expect(result.current.error).toBe('forbidden')
    expect(result.current.supplierNameById.size).toBe(0)
  })
})
