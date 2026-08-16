import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CategoryResponse, Page } from '@/api/types'
import { CategoriasPage } from './CategoriasPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <CategoriasPage />
    </ToastProvider>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const BEBIDAS: CategoryResponse = { id: 'cat-1', company_id: 'c1', parent_id: null, nombre: 'Bebidas', orden: 0, activo: true }
const GASEOSAS: CategoryResponse = { id: 'cat-2', company_id: 'c1', parent_id: 'cat-1', nombre: 'Gaseosas', orden: 0, activo: true }
const CARNES: CategoryResponse = { id: 'cat-3', company_id: 'c1', parent_id: null, nombre: 'Carnes', orden: 1, activo: true }

function mockBackend(initial: CategoryResponse[]) {
  const state = { items: [...initial] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/categories' && method === 'GET') {
      const body: Page<CategoryResponse> = { items: state.items, total: state.items.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/categories' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<CategoryResponse>
      const created: CategoryResponse = {
        id: `cat-${state.items.length + 1}`,
        company_id: 'c1',
        parent_id: payload.parent_id ?? null,
        nombre: payload.nombre ?? '',
        orden: payload.orden ?? 0,
        activo: true,
      }
      state.items.push(created)
      return jsonResponse(created, 201)
    }
    const patchMatch = url.pathname.match(/^\/api\/v1\/categories\/([^/]+)$/)
    if (patchMatch && method === 'PATCH') {
      const id = patchMatch[1]
      const payload = JSON.parse(String(init?.body)) as Partial<CategoryResponse>
      state.items = state.items.map((i) => (i.id === id ? { ...i, ...payload } : i))
      return jsonResponse(state.items.find((i) => i.id === id))
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/categories\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      const target = state.items.find((i) => i.id === id)
      const hasActiveChildren = state.items.some((i) => i.parent_id === id && i.activo)
      if (hasActiveChildren) {
        return jsonResponse(
          { detail: 'Esta categoría tiene subcategorías activas, reubíquelas o desactívelas antes' },
          422,
        )
      }
      state.items = state.items.map((i) => (i.id === id ? { ...i, activo: false } : i))
      return jsonResponse(target)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('CategoriasPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('muestra las subcategorías indentadas justo debajo de su padre', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([BEBIDAS, GASEOSAS, CARNES])

    renderPage()

    await waitFor(() => expect(screen.getByText('Bebidas')).toBeInTheDocument())
    const rows = screen.getAllByRole('row')
    // rows[0] es el header; luego Bebidas, Gaseosas (indentada), Carnes.
    expect(within(rows[1]!).getByText('Bebidas')).toBeInTheDocument()
    expect(within(rows[2]!).getByText('Gaseosas')).toBeInTheDocument()
    expect(within(rows[3]!).getByText('Carnes')).toBeInTheDocument()
  })

  it('colapsar un nodo oculta a sus hijos; expandir los vuelve a mostrar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([BEBIDAS, GASEOSAS, CARNES])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Gaseosas')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Colapsar' }))
    expect(screen.queryByText('Gaseosas')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Expandir' }))
    expect(screen.getByText('Gaseosas')).toBeInTheDocument()
  })

  it('el botón "+" de un nodo abre el Drawer con ese nodo preseleccionado como categoría padre', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([BEBIDAS, CARNES])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Bebidas')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Agregar subcategoría de Bebidas' }))

    expect(screen.getByRole('dialog', { name: 'Nueva subcategoría' })).toBeInTheDocument()
    expect(screen.getByLabelText('Categoría padre')).toHaveValue('cat-1')
  })

  it('editar el orden inline dispara un PATCH y refresca', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([BEBIDAS, CARNES])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Bebidas')).toBeInTheDocument())

    const ordenInput = screen.getByLabelText('Orden de Bebidas')
    await user.clear(ordenInput)
    await user.type(ordenInput, '5')
    await user.tab()

    await waitFor(() => expect(backend.items.find((i) => i.id === 'cat-1')?.orden).toBe(5))
  })

  it('desactivar una categoría con subcategorías activas muestra el error específico en un modal, no un toast', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([BEBIDAS, GASEOSAS])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Bebidas')).toBeInTheDocument())

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const confirmDialog = await screen.findByRole('dialog', { name: 'Desactivar categoría' })
    await user.click(within(confirmDialog).getByRole('button', { name: 'Desactivar' }))

    const errorModal = await screen.findByRole('dialog', { name: 'No se puede desactivar esta categoría' })
    expect(
      within(errorModal).getByText('Esta categoría tiene subcategorías activas, reubíquelas o desactívelas antes'),
    ).toBeInTheDocument()

    // No debe haber quedado además un toast genérico de error.
    expect(screen.queryByText(/No se pudo desactivar la categoría/)).not.toBeInTheDocument()
  })

  it('sin categories.manage no ve "+", Editar, Desactivar ni el botón "Nueva categoría"', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'categories.view' })
    mockBackend([BEBIDAS])

    renderPage()

    await waitFor(() => expect(screen.getByText('Bebidas')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: /Nueva categoría/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Orden de Bebidas')).not.toBeInTheDocument()
  })
})
