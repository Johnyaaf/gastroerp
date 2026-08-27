import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CashRegisterResponse, CashSessionResponse, Page } from '@/api/types'
import { HistorialTurnosPage } from './HistorialTurnosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseActiveLocation = vi.hoisted(() => vi.fn())
vi.mock('@/location/LocationContext', () => ({ useActiveLocation: mockUseActiveLocation }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderPage() {
  return render(
    <ToastProvider>
      <HistorialTurnosPage />
    </ToastProvider>,
  )
}

const CASH_REGISTER: CashRegisterResponse = {
  id: 'cr-1',
  company_id: 'c1',
  location_id: 'loc-1',
  nombre: 'Caja Principal',
  activo: true,
}

function makeSession(overrides: Partial<CashSessionResponse> = {}): CashSessionResponse {
  return {
    id: 'cs-1',
    cash_register_id: 'cr-1',
    usuario_apertura_id: 'u1',
    fondo_inicial: '20000.00',
    abierta_en: '2026-08-27T08:00:00Z',
    cerrada_en: null,
    usuario_cierre_id: null,
    efectivo_esperado: null,
    efectivo_contado: null,
    diferencia: null,
    estado: 'abierta',
    ...overrides,
  }
}

describe('HistorialTurnosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseActiveLocation.mockReturnValue({ selectedLocationId: 'loc-1' })
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista turnos con caja, usuario, montos y estado', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/cash-registers') {
        return jsonResponse({ items: [CASH_REGISTER], total: 1 } satisfies Page<CashRegisterResponse>)
      }
      if (url.pathname === '/api/v1/cash-sessions') {
        const session = makeSession({
          estado: 'cerrada',
          efectivo_esperado: '20000.00',
          efectivo_contado: '20000.00',
          diferencia: '0.00',
        })
        return jsonResponse({ items: [session], total: 1 } satisfies Page<CashSessionResponse>)
      }
      throw new Error(`Ruta no mockeada: ${url.pathname}`)
    })

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Caja Principal')).toHaveLength(2))
    expect(screen.getAllByText('$20000.00')).toHaveLength(2 * 3) // fondo inicial, esperado, contado — cada uno x2 (desktop+mobile)
    // { selector: 'span' } excluye el <option>"Cerrada" del filtro de Estado.
    expect(screen.getAllByText('Cerrada', { selector: 'span' })).toHaveLength(2)
  })

  it('historial paginado: pide offset real al backend y muestra lo que llega en cada página', async () => {
    const calls: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/cash-registers') {
        return jsonResponse({ items: [CASH_REGISTER], total: 1 } satisfies Page<CashRegisterResponse>)
      }
      if (url.pathname === '/api/v1/cash-sessions') {
        calls.push(url.search)
        const offset = Number(url.searchParams.get('offset') ?? '0')
        const session = makeSession({ id: offset === 0 ? 'cs-page-1' : 'cs-page-2', fondo_inicial: offset === 0 ? '1000.00' : '2000.00' })
        return jsonResponse({ items: [session], total: 55 } satisfies Page<CashSessionResponse>)
      }
      throw new Error(`Ruta no mockeada: ${url.pathname}`)
    })
    const user = userEvent.setup()

    renderPage()

    await waitFor(() => expect(screen.getAllByText('$1000.00')).toHaveLength(2))
    expect(screen.getByText('Página 1 de 2')).toBeInTheDocument()

    await user.click(screen.getAllByRole('button', { name: 'Página siguiente' })[0]!)

    await waitFor(() => expect(screen.getAllByText('$2000.00')).toHaveLength(2))
    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument()
    expect(calls.some((s) => s.includes('offset=50'))).toBe(true)
  })

  it('filtro de estado: cambia el query param real enviado al backend', async () => {
    const calls: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/cash-registers') {
        return jsonResponse({ items: [CASH_REGISTER], total: 1 } satisfies Page<CashRegisterResponse>)
      }
      if (url.pathname === '/api/v1/cash-sessions') {
        calls.push(url.search)
        return jsonResponse({ items: [makeSession()], total: 1 } satisfies Page<CashSessionResponse>)
      }
      throw new Error(`Ruta no mockeada: ${url.pathname}`)
    })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(calls.length).toBeGreaterThan(0))

    await user.selectOptions(screen.getByLabelText('Estado'), 'cerrada')

    await waitFor(() => expect(calls.some((s) => s.includes('estado=cerrada'))).toBe(true))
  })

  it('sin turnos: muestra el estado vacío', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/v1/cash-registers') {
        return jsonResponse({ items: [], total: 0 } satisfies Page<CashRegisterResponse>)
      }
      if (url.pathname === '/api/v1/cash-sessions') {
        return jsonResponse({ items: [], total: 0 } satisfies Page<CashSessionResponse>)
      }
      throw new Error(`Ruta no mockeada: ${url.pathname}`)
    })

    renderPage()

    expect(await screen.findByText('Todavía no hay turnos en el historial')).toBeInTheDocument()
  })
})
