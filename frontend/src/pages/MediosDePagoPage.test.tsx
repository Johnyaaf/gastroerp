import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { Page, PaymentMethodResponse } from '@/api/types'
import { MediosDePagoPage } from './MediosDePagoPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <MediosDePagoPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

// Nombres deliberadamente distintos de la etiqueta de su tipo (evita que
// "Efectivo" como nombre choque con "Efectivo" como label de tipo en las
// aserciones de conteo).
const EFECTIVO: PaymentMethodResponse = { id: 'pm-1', company_id: 'c1', nombre: 'Caja chica', tipo: 'efectivo', activo: true }
const TARJETA: PaymentMethodResponse = { id: 'pm-2', company_id: 'c1', nombre: 'Débito/Crédito', tipo: 'tarjeta', activo: true }

function mockBackend(initial: PaymentMethodResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/payment-methods' && method === 'GET') {
      const body: Page<PaymentMethodResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/payment-methods' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<PaymentMethodResponse>
      const created: PaymentMethodResponse = {
        id: `pm-${state.items.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        tipo: payload.tipo ?? 'efectivo',
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/payment-methods\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('MediosDePagoPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('ADMIN ve el botón "Nuevo" y las acciones de fila', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([EFECTIVO, TARJETA])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja chica')).toHaveLength(2))
    expect(screen.getByRole('button', { name: /Nuevo medio de pago/ })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Editar' }).length).toBeGreaterThan(0)
  })

  it('sin payment_methods.manage no ve el botón "Nuevo" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'payment_methods.view' })
    mockBackend([EFECTIVO])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja chica')).toHaveLength(2))
    expect(screen.queryByRole('button', { name: /Nuevo medio de pago/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('deshabilita "Desactivar" con tooltip cuando es el único medio de pago activo', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const inactiveTarjeta: PaymentMethodResponse = { ...TARJETA, activo: false }
    mockBackend([EFECTIVO, inactiveTarjeta])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja chica')).toHaveLength(2))
    const disabled = screen.getAllByRole('button', { name: 'Desactivar' }).filter((b) => (b as HTMLButtonElement).disabled)
    expect(disabled.length).toBeGreaterThan(0)
    expect(disabled[0]!.closest('span')).toHaveAttribute(
      'title',
      'No puedes desactivar el único medio de pago activo.',
    )
  })

  it('crear un medio de pago: abre el Drawer, envía el formulario y refresca', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([EFECTIVO])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Caja chica')).toHaveLength(2))

    await user.click(screen.getByRole('button', { name: /Nuevo medio de pago/ }))
    await user.type(screen.getByLabelText('Nombre'), 'Pago vía app')
    await user.selectOptions(screen.getByLabelText('Tipo'), 'transferencia')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getAllByText('Pago vía app')).toHaveLength(2))
    expect(screen.getByText('Medio de pago creado correctamente.')).toBeInTheDocument()
  })

  it('desactivar pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([EFECTIVO, TARJETA])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Caja chica')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar medio de pago' })
    expect(within(dialog).getByText(/¿Confirmas desactivar/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.items.find((i) => i.id === 'pm-1')?.activo).toBe(false))
  })
})
