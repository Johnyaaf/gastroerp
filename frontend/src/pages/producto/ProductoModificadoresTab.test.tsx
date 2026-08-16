import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { ModifierGroupResponse, Page, ProductModifierResponse } from '@/api/types'
import { ProductoModificadoresTab } from './ProductoModificadoresTab'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderTab() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <ProductoModificadoresTab productId="p-1" />
      </ToastProvider>
    </MemoryRouter>,
  )
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const GRUPO_EXTRAS: ModifierGroupResponse = {
  id: 'g-1',
  company_id: 'c1',
  nombre: 'Extras',
  tipo_seleccion: 'multiple',
  obligatorio: false,
  min_selecciones: 0,
  max_selecciones: 3,
  activo: true,
}
const GRUPO_PUNTO_COCCION: ModifierGroupResponse = {
  id: 'g-2',
  company_id: 'c1',
  nombre: 'Punto de cocción',
  tipo_seleccion: 'unica',
  obligatorio: true,
  min_selecciones: 1,
  max_selecciones: 1,
  activo: true,
}

function mockBackend(groups: ModifierGroupResponse[], associations: ProductModifierResponse[]) {
  const state = { associations: [...associations] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/modifier-groups' && method === 'GET') {
      return jsonResponse({ items: groups, total: groups.length } satisfies Page<ModifierGroupResponse>)
    }
    if (url.pathname === '/api/v1/products/p-1/modifier-groups' && method === 'GET') {
      return jsonResponse(state.associations)
    }
    if (url.pathname === '/api/v1/products/p-1/modifier-groups' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as { modifier_group_id: string }
      const created: ProductModifierResponse = {
        id: `assoc-${state.associations.length + 1}`,
        product_id: 'p-1',
        product_variant_id: null,
        modifier_group_id: payload.modifier_group_id,
      }
      state.associations.push(created)
      return jsonResponse(created, 201)
    }
    const detachMatch = url.pathname.match(/^\/api\/v1\/products\/p-1\/modifier-groups\/([^/]+)$/)
    if (detachMatch && method === 'DELETE') {
      const id = detachMatch[1]
      state.associations = state.associations.filter((a) => a.id !== id)
      return new Response(null, { status: 204 })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ProductoModificadoresTab', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('muestra los grupos existentes como checkboxes, marcados según la asociación real', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend(
      [GRUPO_EXTRAS, GRUPO_PUNTO_COCCION],
      [{ id: 'assoc-1', product_id: 'p-1', product_variant_id: null, modifier_group_id: 'g-1' }],
    )

    renderTab()

    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())
    expect(screen.getByRole('checkbox', { name: /Extras/ })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: /Punto de cocción/ })).not.toBeChecked()
  })

  it('sin ningún grupo en la empresa, muestra un enlace a la pantalla Modificadores', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([], [])

    renderTab()

    expect(await screen.findByText('Todavía no hay grupos de modificadores en la empresa')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a Modificadores' })).toHaveAttribute('href', '/modificadores')
  })

  it('marcar un checkbox asocia el grupo; desmarcarlo lo desasocia', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([GRUPO_EXTRAS], [])
    const user = userEvent.setup()

    renderTab()
    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())

    await user.click(screen.getByRole('checkbox', { name: /Extras/ }))
    await waitFor(() => expect(backend.associations).toHaveLength(1))
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Extras/ })).toBeChecked())

    await user.click(screen.getByRole('checkbox', { name: /Extras/ }))
    await waitFor(() => expect(backend.associations).toHaveLength(0))
  })

  it('sin products.manage, los checkboxes quedan deshabilitados', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.view' })
    mockBackend([GRUPO_EXTRAS], [])

    renderTab()

    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())
    expect(screen.getByRole('checkbox', { name: /Extras/ })).toBeDisabled()
  })
})
