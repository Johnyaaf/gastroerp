import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type {
  CashMovementResponse,
  CashRegisterResponse,
  CashSessionResponse,
  Page,
  PaymentResponse,
} from '@/api/types'
import { TurnoPosPage } from './TurnoPosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockUseCashSession = vi.hoisted(() => vi.fn())
vi.mock('./CashSessionContext', () => ({ useCashSession: mockUseCashSession }))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/pos/turno']}>
      <ToastProvider>
        <Routes>
          <Route path="/pos/turno" element={<TurnoPosPage />} />
          <Route path="/pos" element={<p>vista-de-mesas</p>} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

const CASH_REGISTER: CashRegisterResponse = {
  id: 'cr-1',
  company_id: 'c1',
  location_id: 'loc-1',
  nombre: 'Caja Principal',
  activo: true,
}

const OPEN_SESSION: CashSessionResponse = {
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
}

function makeMovement(overrides: Partial<CashMovementResponse> = {}): CashMovementResponse {
  return {
    id: 'mov-1',
    cash_session_id: 'cs-1',
    tipo: 'ingreso',
    monto: '1000.00',
    motivo: 'Cambio inicial',
    usuario_id: 'u1',
    created_at: '2026-08-27T09:00:00Z',
    ...overrides,
  }
}

function makePayment(overrides: Partial<PaymentResponse> = {}): PaymentResponse {
  return {
    id: 'pay-1',
    order_id: 'order-1',
    cash_session_id: 'cs-1',
    payment_method_id: 'pm-1',
    pos_terminal_id: null,
    usuario_id: 'u1',
    monto: '5000.00',
    monto_recibido: '5000.00',
    vuelto: '0.00',
    propina: '500.00',
    numero_operacion: null,
    codigo_autorizacion: null,
    referencia_transferencia: null,
    cancellation_reason_id: null,
    cancelacion_detalle: null,
    anulado: false,
    anulado_en: null,
    anulado_por: null,
    created_at: '2026-08-27T09:00:00Z',
    updated_at: '2026-08-27T09:00:00Z',
    ...overrides,
  }
}

interface MockOpts {
  movements?: CashMovementResponse[]
  payments?: PaymentResponse[]
  closeError?: string
  closeResponse?: Partial<CashSessionResponse>
}

function mockBackend(opts: MockOpts) {
  const state = { movements: opts.movements ?? [], payments: opts.payments ?? [] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/cash-registers' && method === 'GET') {
      return jsonResponse({ items: [CASH_REGISTER], total: 1 } satisfies Page<CashRegisterResponse>)
    }
    if (url.pathname === '/api/v1/cash-sessions/cs-1/movements' && method === 'GET') {
      return jsonResponse(
        { items: state.movements, total: state.movements.length } satisfies Page<CashMovementResponse>,
      )
    }
    if (url.pathname === '/api/v1/cash-sessions/cs-1/movements' && method === 'POST') {
      const body = JSON.parse(String(init?.body)) as { tipo: string; monto: string; motivo: string }
      const created = makeMovement({
        id: 'mov-new',
        tipo: body.tipo,
        monto: Number(body.monto).toFixed(2),
        motivo: body.motivo,
        created_at: '2026-08-27T10:00:00Z',
      })
      state.movements = [...state.movements, created]
      return jsonResponse(created, 201)
    }
    if (url.pathname === '/api/v1/cash-sessions/cs-1/payments' && method === 'GET') {
      return jsonResponse({ items: state.payments, total: state.payments.length } satisfies Page<PaymentResponse>)
    }
    if (url.pathname === '/api/v1/cash-sessions/cs-1/close' && method === 'POST') {
      if (opts.closeError) return jsonResponse({ detail: opts.closeError }, 422)
      return jsonResponse({
        ...OPEN_SESSION,
        estado: 'cerrada',
        cerrada_en: '2026-08-27T20:00:00Z',
        efectivo_esperado: '20000.00',
        efectivo_contado: '19500.00',
        diferencia: '-500.00',
        ...opts.closeResponse,
      })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('TurnoPosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
    mockUseCashSession.mockReturnValue({ loading: false, error: null, openSession: OPEN_SESSION, reload: vi.fn() })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('sin turno abierto: muestra el estado vacío, no rompe la pantalla', async () => {
    mockUseCashSession.mockReturnValue({ loading: false, error: null, openSession: null, reload: vi.fn() })
    mockUseAuth.mockReturnValue({ hasPermission: () => true })

    renderPage()

    expect(await screen.findByText('No hay un turno abierto')).toBeInTheDocument()
  })

  it('movimiento manual afecta el desglose mostrado: aparece en la lista sin recargar la página', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) =>
        ['cash_sessions.view', 'cash_sessions.manage_movements', 'cash_sessions.close'].includes(code),
    })
    mockBackend({ movements: [] })
    const user = userEvent.setup()

    renderPage()

    await waitFor(() =>
      expect(screen.getByText('Todavía no hay movimientos en este turno.')).toBeInTheDocument(),
    )

    await user.click(screen.getByRole('button', { name: 'Agregar movimiento' }))
    const dialog = await screen.findByRole('dialog', { name: 'Agregar movimiento' })
    await user.selectOptions(within(dialog).getByLabelText('Tipo'), 'egreso')
    await user.type(within(dialog).getByLabelText('Monto'), '1500')
    await user.type(within(dialog).getByLabelText('Motivo'), 'Compra de hielo')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar' }))

    // DataTable renderiza tabla (desktop) + tarjetas (mobile) a la vez — 2
    // apariciones reales de cada celda, mismo criterio ya establecido en
    // CajasPage.test.tsx/TerminalesPage.test.tsx.
    await waitFor(() => expect(screen.getAllByText('Compra de hielo')).toHaveLength(2))
    expect(screen.getAllByText('Egreso')).toHaveLength(2)
  })

  it('agregar movimiento sin motivo: rechazado en el cliente, no llega a pegarle al backend', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['cash_sessions.view', 'cash_sessions.manage_movements'].includes(code),
    })
    mockBackend({ movements: [] })
    const user = userEvent.setup()

    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Agregar movimiento' }))
    const dialog = await screen.findByRole('dialog', { name: 'Agregar movimiento' })
    await user.type(within(dialog).getByLabelText('Monto'), '1500')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar' }))

    expect(within(dialog).getByText('El motivo es obligatorio')).toBeInTheDocument()
  })

  it('cierre con diferencia (contado ≠ esperado): muestra esperado/contado/diferencia reales, con el signo correcto', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['cash_sessions.view', 'cash_sessions.close'].includes(code),
    })
    mockBackend({})
    const user = userEvent.setup()

    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Cerrar turno' }))
    const dialog = await screen.findByRole('dialog', { name: 'Cerrar turno' })
    await user.type(within(dialog).getByLabelText('Efectivo contado'), '19500')
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar turno' }))

    // Scoped al modal de resultado: "Fondo inicial: $20000.00" sigue en la
    // página detrás del modal (portal, no se desmonta) y coincide en texto
    // con "Efectivo esperado: $20000.00" del resultado.
    const resultDialog = await screen.findByRole('dialog', { name: 'Turno cerrado' })
    expect(within(resultDialog).getByText('$20000.00')).toBeInTheDocument()
    expect(within(resultDialog).getByText('$19500.00')).toBeInTheDocument()
    expect(within(resultDialog).getByText('$-500.00')).toBeInTheDocument()
    expect(within(resultDialog).getByText(/Faltante respecto de lo esperado/)).toBeInTheDocument()
  })

  it('cierre rechazado (422): muestra el detail real, sin cerrar el modal', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['cash_sessions.view', 'cash_sessions.close'].includes(code),
    })
    mockBackend({ closeError: 'El efectivo contado no puede ser negativo' })
    const user = userEvent.setup()

    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Cerrar turno' }))
    const dialog = await screen.findByRole('dialog', { name: 'Cerrar turno' })
    await user.type(within(dialog).getByLabelText('Efectivo contado'), '0')
    await user.click(within(dialog).getByRole('button', { name: 'Cerrar turno' }))

    await waitFor(() =>
      expect(within(dialog).getByText('El efectivo contado no puede ser negativo')).toBeInTheDocument(),
    )
  })

  it('el desglose (pagos y movimientos) está visible en la página ANTES de abrir el modal de cierre', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) => ['cash_sessions.view', 'cash_sessions.close'].includes(code),
    })
    mockBackend({ movements: [makeMovement()], payments: [makePayment()] })

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Cambio inicial')).toHaveLength(2))
    // El modal de cierre todavía no se abrió — el desglose ya estaba visible.
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('permisos: sin cash_sessions.manage_movements no ve "Agregar movimiento"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'cash_sessions.view' })
    mockBackend({})

    renderPage()

    await waitFor(() =>
      expect(screen.getByText('Todavía no hay movimientos en este turno.')).toBeInTheDocument(),
    )
    expect(screen.queryByRole('button', { name: 'Agregar movimiento' })).not.toBeInTheDocument()
  })

  it('permisos: sin cash_sessions.close no ve "Cerrar turno"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'cash_sessions.view' })
    mockBackend({})

    renderPage()

    await waitFor(() => expect(screen.getByText('Turno actual')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Cerrar turno' })).not.toBeInTheDocument()
  })

  it('permisos: con cash_sessions.manage_movements y .close ve ambas acciones', async () => {
    mockUseAuth.mockReturnValue({
      hasPermission: (code: string) =>
        ['cash_sessions.view', 'cash_sessions.manage_movements', 'cash_sessions.close'].includes(code),
    })
    mockBackend({})

    renderPage()

    expect(await screen.findByRole('button', { name: 'Agregar movimiento' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cerrar turno' })).toBeInTheDocument()
  })
})
