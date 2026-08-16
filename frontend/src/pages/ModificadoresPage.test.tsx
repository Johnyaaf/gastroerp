import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { ModifierGroupResponse, ModifierResponse, Page } from '@/api/types'
import { ModificadoresPage } from './ModificadoresPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <ModificadoresPage />
    </ToastProvider>,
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

const MODIFICADOR_QUESO: ModifierResponse = {
  id: 'm-1',
  modifier_group_id: 'g-1',
  nombre: 'Extra queso',
  precio_adicional: '500',
  ingredient_id: null,
  cantidad_ingrediente: null,
  activo: true,
}

function mockBackend(groups: ModifierGroupResponse[], modifiersByGroup: Record<string, ModifierResponse[]>) {
  const state = {
    groups: [...groups],
    modifiers: { ...modifiersByGroup } as Record<string, ModifierResponse[]>,
  }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/modifier-groups' && method === 'GET') {
      return jsonResponse({ items: state.groups, total: state.groups.length } satisfies Page<ModifierGroupResponse>)
    }
    if (url.pathname === '/api/v1/modifier-groups' && method === 'POST') {
      const payload = JSON.parse(String(init?.body)) as Partial<ModifierGroupResponse>
      const created: ModifierGroupResponse = {
        id: `g-${state.groups.length + 1}`,
        company_id: 'c1',
        nombre: payload.nombre ?? '',
        tipo_seleccion: payload.tipo_seleccion ?? 'multiple',
        obligatorio: payload.obligatorio ?? false,
        min_selecciones: payload.min_selecciones ?? 0,
        max_selecciones: payload.max_selecciones ?? 1,
        activo: true,
      }
      state.groups.push(created)
      state.modifiers[created.id] = []
      return jsonResponse(created, 201)
    }
    const deactivateGroupMatch = url.pathname.match(/^\/api\/v1\/modifier-groups\/([^/]+)\/deactivate$/)
    if (deactivateGroupMatch && method === 'POST') {
      const id = deactivateGroupMatch[1]!
      state.groups = state.groups.map((g) => (g.id === id ? { ...g, activo: false } : g))
      return jsonResponse(state.groups.find((g) => g.id === id))
    }

    const modifiersListMatch = url.pathname.match(/^\/api\/v1\/modifier-groups\/([^/]+)\/modifiers$/)
    if (modifiersListMatch && method === 'GET') {
      const groupId = modifiersListMatch[1]!
      const items = state.modifiers[groupId] ?? []
      return jsonResponse({ items, total: items.length } satisfies Page<ModifierResponse>)
    }
    if (modifiersListMatch && method === 'POST') {
      const groupId = modifiersListMatch[1]!
      const payload = JSON.parse(String(init?.body)) as Partial<ModifierResponse>
      const created: ModifierResponse = {
        id: `m-${Date.now()}`,
        modifier_group_id: groupId,
        nombre: payload.nombre ?? '',
        precio_adicional: payload.precio_adicional ?? '0',
        ingredient_id: null,
        cantidad_ingrediente: null,
        activo: true,
      }
      state.modifiers[groupId] = [...(state.modifiers[groupId] ?? []), created]
      return jsonResponse(created, 201)
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('ModificadoresPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista grupos con tipo de selección y obligatoriedad', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([GRUPO_EXTRAS], { 'g-1': [] })

    renderPage()

    expect(await screen.findByText('Extras')).toBeInTheDocument()
    expect(screen.getByText('Múltiple')).toBeInTheDocument()
  })

  it('crear un grupo: al elegir selección única, el máximo queda fijo en 1 y no editable', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([], {})
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Todavía no hay grupos de modificadores')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: /Nuevo grupo/ }))
    await user.selectOptions(screen.getByLabelText('Tipo de selección'), 'unica')

    expect(screen.getByLabelText('Máximo de selecciones')).toHaveValue(1)
    expect(screen.getByLabelText('Máximo de selecciones')).toBeDisabled()
  })

  it('expandir un grupo carga y muestra sus modificadores existentes', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([GRUPO_EXTRAS], { 'g-1': [MODIFICADOR_QUESO] })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Expandir Extras' }))

    expect(await screen.findByText('Extra queso')).toBeInTheDocument()
    expect(screen.getByText('$500')).toBeInTheDocument()
  })

  it('agregar un modificador con la fila inline lo crea y refresca la lista', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([GRUPO_EXTRAS], { 'g-1': [] })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Expandir Extras' }))
    await waitFor(() => expect(screen.getByText('Este grupo todavía no tiene modificadores.')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Agregar modificador' }))
    await user.type(screen.getByLabelText('Nombre'), 'Extra tocino')
    await user.type(screen.getByLabelText('Precio adicional'), '700')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.modifiers['g-1']).toHaveLength(1))
    expect(await screen.findByText('Extra tocino')).toBeInTheDocument()
  })

  it('desactivar un grupo pide confirmación', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([GRUPO_EXTRAS], { 'g-1': [] })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Desactivar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar grupo de modificadores' })
    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.groups.find((g) => g.id === 'g-1')?.activo).toBe(false))
  })

  it('sin modifier_groups.manage no ve "Nuevo grupo" ni acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'modifier_groups.view' })
    mockBackend([GRUPO_EXTRAS], { 'g-1': [] })

    renderPage()

    await waitFor(() => expect(screen.getByText('Extras')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: /Nuevo grupo/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Desactivar' })).not.toBeInTheDocument()
  })
})
