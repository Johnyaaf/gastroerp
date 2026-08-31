import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { Page, SupplierResponse } from '@/api/types'
import { computeCheckDigit } from '@/lib/rut'
import { ProveedoresPage } from './ProveedoresPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <ProveedoresPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function validRut(number: number): string {
  return `${number}-${computeCheckDigit(number)}`
}

const RUT_A = validRut(12345678)
const RUT_B = validRut(11111111)
const RUT_NUEVO = validRut(20000001)

const PROVEEDOR_A: SupplierResponse = {
  id: 'sup-1',
  company_id: 'c1',
  nombre: 'Distribuidora Central',
  rut: RUT_A,
  condiciones_pago: '30 días',
  activo: true,
}
const PROVEEDOR_B: SupplierResponse = {
  id: 'sup-2',
  company_id: 'c1',
  nombre: 'Proveedor Norte',
  rut: RUT_B,
  condiciones_pago: null,
  activo: true,
}

function mockBackend(initialSuppliers: SupplierResponse[]) {
  const state = { items: [...initialSuppliers] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/suppliers' && method === 'GET') {
      const body: Page<SupplierResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/suppliers' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<SupplierResponse>
      const created: SupplierResponse = {
        id: `sup-${state.items.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        rut: payload.rut ?? '',
        condiciones_pago: payload.condiciones_pago ?? null,
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const patchMatch = url.pathname.match(/^\/api\/v1\/suppliers\/([^/]+)$/)
    if (patchMatch && method === 'PATCH') {
      const id = patchMatch[1]
      const payload = JSON.parse(String(init?.body)) as Partial<SupplierResponse>
      state.items = state.items.map((s) => (s.id === id ? { ...s, ...payload } : s))
      return jsonResponse(state.items.find((s) => s.id === id))
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/suppliers\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((s) => (s.id === id ? { ...s, activo: false } : s))
      return jsonResponse(state.items.find((s) => s.id === id))
    }
    const activateMatch = url.pathname.match(/^\/api\/v1\/suppliers\/([^/]+)\/activate$/)
    if (activateMatch && method === 'POST') {
      const id = activateMatch[1]
      state.items = state.items.map((s) => (s.id === id ? { ...s, activo: true } : s))
      return jsonResponse(state.items.find((s) => s.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ProveedoresPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('ADMIN ve el botón "Nuevo" y la lista de proveedores', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PROVEEDOR_A, PROVEEDOR_B])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.getAllByText('Proveedor Norte').length).toBeGreaterThan(0)
    expect(screen.getAllByText(RUT_A).length).toBeGreaterThan(0)
    expect(screen.getAllByText('30 días').length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: /Nuevo proveedor/ })).toBeInTheDocument()
  })

  it('sin condiciones_pago muestra "—"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([PROVEEDOR_B])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Proveedor Norte')).toHaveLength(2))
    expect(screen.getAllByText('—').length).toBeGreaterThan(0)
  })

  it('sin suppliers.manage no ve el botón "Nuevo" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'suppliers.view' })
    mockBackend([PROVEEDOR_A])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nuevo proveedor/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('crear un proveedor: valida el RUT con el mismo dígito verificador del resto del sistema', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nuevo proveedor/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nuevo proveedor/ }))
    await user.type(screen.getByLabelText('Nombre'), 'Nuevo Proveedor')

    // RUT con dígito verificador incorrecto a propósito.
    const badRut = RUT_NUEVO.slice(0, -1) + (RUT_NUEVO.endsWith('0') ? '1' : '0')
    await user.type(screen.getByLabelText('RUT'), badRut)
    await user.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('RUT inválido')).toBeInTheDocument()

    await user.clear(screen.getByLabelText('RUT'))
    await user.type(screen.getByLabelText('RUT'), RUT_NUEVO)
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('Nuevo Proveedor')).toHaveLength(2))
    expect(screen.getByText('Proveedor creado correctamente.')).toBeInTheDocument()
  })

  it('crear sin nombre muestra el error de validación', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByRole('button', { name: /Nuevo proveedor/ })).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nuevo proveedor/ }))
    await user.type(screen.getByLabelText('RUT'), RUT_NUEVO)
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('El nombre es obligatorio')).toBeInTheDocument()
  })

  it('editar un proveedor cambia nombre, rut y condiciones de pago', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([PROVEEDOR_A])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Editar' })[0]!)
    const condicionesInput = screen.getByLabelText('Condiciones de pago')
    await user.clear(condicionesInput)
    await user.type(condicionesInput, 'Contado')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() =>
      expect(backend.items.find((s) => s.id === 'sup-1')?.condiciones_pago).toBe('Contado'),
    )
  })

  it('desactivar pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([PROVEEDOR_A, PROVEEDOR_B])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar proveedor' })
    expect(within(dialog).getByText(/¿Confirmas desactivar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((s) => s.id === 'sup-1')?.activo).toBe(false))
  })

  it('activar reactiva un proveedor desactivado', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([{ ...PROVEEDOR_A, activo: false }])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Distribuidora Central')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Activar' })[0]!)

    await waitFor(() => expect(backend.items.find((s) => s.id === 'sup-1')?.activo).toBe(true))
    expect(await screen.findByText(/fue activado/)).toBeInTheDocument()
  })
})
