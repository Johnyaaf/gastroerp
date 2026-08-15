import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { LocationResponse, Page, RoleResponse, UserResponse } from '@/api/types'
import { UsuariosPage } from './UsuariosPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <UsuariosPage />
      </ToastProvider>
    </MemoryRouter>,
  )
}

const LOCATION_CENTRO: LocationResponse = {
  id: 'loc-1',
  company_id: 'c1',
  nombre: 'Local Centro',
  direccion: null,
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}
const ROLE_ADMIN: RoleResponse = { id: 'role-admin', company_id: 'c1', code: 'ADMIN', nombre: 'Administrador' }
const ROLE_CAJERO: RoleResponse = { id: 'role-cajero', company_id: 'c1', code: 'CAJERO', nombre: 'Cajero' }

const USER_ADMIN: UserResponse = {
  id: 'user-1',
  company_id: 'c1',
  role_id: 'role-admin',
  email: 'admin@test.com',
  nombre: 'Ana Admin',
  activo: true,
  location_ids: ['loc-1'],
}
const USER_CAJERO_INACTIVO: UserResponse = {
  id: 'user-2',
  company_id: 'c1',
  role_id: 'role-cajero',
  email: 'cajero@test.com',
  nombre: 'Carlos Cajero',
  activo: false,
  location_ids: ['loc-1'],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function mockBackend(users: UserResponse[]) {
  const state = { users: [...users] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/users' && method === 'GET') {
      const body: Page<UserResponse> = { items: state.users, total: state.users.length }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/roles' && method === 'GET') {
      const body: Page<RoleResponse> = { items: [ROLE_ADMIN, ROLE_CAJERO], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      const body: Page<LocationResponse> = { items: [LOCATION_CENTRO], total: 1 }
      return jsonResponse(body)
    }
    const deactivateMatch = url.pathname.match(/^\/api\/v1\/users\/([^/]+)\/deactivate$/)
    if (deactivateMatch && method === 'POST') {
      const id = deactivateMatch[1]
      state.users = state.users.map((u) => (u.id === id ? { ...u, activo: false } : u))
      return jsonResponse(state.users.find((u) => u.id === id))
    }
    const resetMatch = url.pathname.match(/^\/api\/v1\/users\/([^/]+)\/reset-password$/)
    if (resetMatch && method === 'POST') {
      return new Response(null, { status: 204 })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('UsuariosPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista usuarios con su rol y estado, y muestra los filtros', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([USER_ADMIN, USER_CAJERO_INACTIVO])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))
    expect(screen.getAllByText('Administrador').length).toBeGreaterThan(0)
    expect(screen.getByLabelText('Rol')).toBeInTheDocument()
    expect(screen.getByLabelText('Estado')).toBeInTheDocument()
    expect(screen.getByLabelText('Local')).toBeInTheDocument()
  })

  it('filtrar por rol muestra solo los usuarios de ese rol', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([USER_ADMIN, USER_CAJERO_INACTIVO])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))

    await user.selectOptions(screen.getByLabelText('Rol'), 'role-cajero')

    await waitFor(() => expect(screen.queryByText('Ana Admin')).not.toBeInTheDocument())
    expect(screen.getAllByText('Carlos Cajero')).toHaveLength(2)
  })

  it('filtrar por estado "Activo" oculta a los usuarios inactivos', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([USER_ADMIN, USER_CAJERO_INACTIVO])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))

    await user.selectOptions(screen.getByLabelText('Estado'), 'true')

    await waitFor(() => expect(screen.queryByText('Carlos Cajero')).not.toBeInTheDocument())
    expect(screen.getAllByText('Ana Admin')).toHaveLength(2)
  })

  it('sin permiso de edición no muestra la columna de acciones', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'users.view' })
    mockBackend([USER_ADMIN])

    renderPage()

    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))
    expect(screen.queryByText('Editar')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Desactivar' })).not.toBeInTheDocument()
  })

  it('desactivar un usuario pide confirmación antes de llamar al backend', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend([USER_ADMIN])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Desactivar' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar usuario' })
    expect(within(dialog).getByText(/¿Confirmas desactivar a "Ana Admin"\?/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    await waitFor(() => expect(backend.users.find((u) => u.id === 'user-1')?.activo).toBe(false))
  })

  it('resetear contraseña exige mínimo 8 caracteres y usa un ConfirmDialog propio', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend([USER_ADMIN])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getAllByText('Ana Admin')).toHaveLength(2))

    await user.click(screen.getAllByRole('button', { name: 'Resetear contraseña' })[0]!)
    const dialog = await screen.findByRole('dialog', { name: 'Resetear contraseña' })

    await user.type(within(dialog).getByLabelText('Nueva contraseña'), 'corta')
    await user.click(within(dialog).getByRole('button', { name: 'Resetear contraseña' }))
    expect(await within(dialog).findByText('La contraseña debe tener al menos 8 caracteres')).toBeInTheDocument()

    await user.type(within(dialog).getByLabelText('Nueva contraseña'), '-larga-123')
    await user.click(within(dialog).getByRole('button', { name: 'Resetear contraseña' }))

    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Resetear contraseña' })).not.toBeInTheDocument())
    expect(await screen.findByText(/Contraseña de "Ana Admin" actualizada/)).toBeInTheDocument()
  })
})
