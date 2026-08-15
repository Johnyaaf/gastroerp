import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { LocationResponse, Page, RoleResponse, UserResponse } from '@/api/types'
import { UsuarioFormPage } from './UsuarioFormPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const LOCATION_CENTRO: LocationResponse = {
  id: 'loc-1',
  company_id: 'c1',
  nombre: 'Local Centro',
  direccion: null,
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}
const LOCATION_NORTE: LocationResponse = {
  id: 'loc-2',
  company_id: 'c1',
  nombre: 'Local Norte',
  direccion: null,
  moneda: 'CLP',
  zona_horaria: 'America/Santiago',
  activo: true,
}
const ROLE_ADMIN: RoleResponse = { id: 'role-admin', company_id: 'c1', code: 'ADMIN', nombre: 'Administrador' }
const ROLE_CAJERO: RoleResponse = { id: 'role-cajero', company_id: 'c1', code: 'CAJERO', nombre: 'Cajero' }

const EXISTING_USER: UserResponse = {
  id: 'user-1',
  company_id: 'c1',
  role_id: 'role-cajero',
  email: 'cajero@test.com',
  nombre: 'Carlos Cajero',
  activo: true,
  location_ids: ['loc-1'],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route path="/usuarios" element={<p>Lista de usuarios</p>} />
          <Route path="/usuarios/nuevo" element={<UsuarioFormPage />} />
          <Route path="/usuarios/:userId/editar" element={<UsuarioFormPage />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

function mockBackend() {
  const created: { payload?: Record<string, unknown> } = {}
  const updated: { payload?: Record<string, unknown> } = {}

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/roles' && method === 'GET') {
      const body: Page<RoleResponse> = { items: [ROLE_ADMIN, ROLE_CAJERO], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/locations' && method === 'GET') {
      const body: Page<LocationResponse> = { items: [LOCATION_CENTRO, LOCATION_NORTE], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/users/user-1' && method === 'GET') {
      return jsonResponse(EXISTING_USER)
    }
    if (url.pathname === '/api/v1/users' && method === 'POST') {
      created.payload = JSON.parse(String(init?.body))
      return jsonResponse({ ...EXISTING_USER, id: 'user-2', ...created.payload }, 201)
    }
    if (url.pathname === '/api/v1/users/user-1' && method === 'PATCH') {
      updated.payload = JSON.parse(String(init?.body))
      return jsonResponse({ ...EXISTING_USER, ...updated.payload })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return { created, updated }
}

describe('UsuarioFormPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('crear: exige nombre, email, contraseña (min 8), rol y al menos un local', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: true }, hasPermission: () => true })
    mockBackend()
    const user = userEvent.setup()

    renderAt('/usuarios/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('El nombre es obligatorio')).toBeInTheDocument()
    expect(screen.getByText('El email es obligatorio')).toBeInTheDocument()
    expect(screen.getByText('La contraseña debe tener al menos 8 caracteres')).toBeInTheDocument()
    const alerts = screen.getAllByRole('alert')
    expect(alerts.some((alert) => alert.textContent === 'Selecciona un rol')).toBe(true)
    expect(screen.getByText('Debe asignar al menos un local')).toBeInTheDocument()
  })

  it('crear: ADMIN puede asignar el rol ADMIN a otro usuario', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: true }, hasPermission: () => true })
    mockBackend()

    renderAt('/usuarios/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    const roleOptions = Array.from(screen.getByLabelText('Rol').querySelectorAll('option')).map((o) => o.textContent)
    expect(roleOptions).toContain('Administrador')
  })

  it('crear: un GERENTE (no ADMIN) no ve la opción ADMIN en el selector de rol', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: false }, hasPermission: () => true })
    mockBackend()

    renderAt('/usuarios/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    const roleOptions = Array.from(screen.getByLabelText('Rol').querySelectorAll('option')).map((o) => o.textContent)
    expect(roleOptions).not.toContain('Administrador')
    expect(roleOptions).toContain('Cajero')
  })

  it('crear: envía el formulario válido y navega de vuelta al listado', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: true }, hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/usuarios/nuevo')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toBeInTheDocument())

    await user.type(screen.getByLabelText('Nombre'), 'Nuevo Usuario')
    await user.type(screen.getByLabelText('Email'), 'nuevo@test.com')
    await user.type(screen.getByLabelText('Contraseña'), 'clave-segura-123')
    await user.selectOptions(screen.getByLabelText('Rol'), 'role-cajero')
    await user.click(screen.getByRole('checkbox', { name: 'Local Centro' }))

    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(screen.getByText('Lista de usuarios')).toBeInTheDocument())
    expect(backend.created.payload).toMatchObject({
      nombre: 'Nuevo Usuario',
      email: 'nuevo@test.com',
      role_id: 'role-cajero',
      location_ids: ['loc-1'],
    })
  })

  it('editar: precarga los datos del usuario (incluidos sus locales) y no permite tocar el email', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: true }, hasPermission: () => true })
    mockBackend()

    renderAt('/usuarios/user-1/editar')

    await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Carlos Cajero'))
    expect(screen.getByLabelText('Email')).toHaveValue('cajero@test.com')
    expect(screen.getByLabelText('Email')).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: 'Local Centro' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Local Norte' })).not.toBeChecked()
    expect(screen.queryByLabelText('Contraseña')).not.toBeInTheDocument()
  })

  it('editar: si no se toca el rol, no se reenvía role_id en el PATCH', async () => {
    mockUseAuth.mockReturnValue({ me: { is_admin: true }, hasPermission: () => true })
    const backend = mockBackend()
    const user = userEvent.setup()

    renderAt('/usuarios/user-1/editar')
    await waitFor(() => expect(screen.getByLabelText('Nombre')).toHaveValue('Carlos Cajero'))

    await user.click(screen.getByRole('checkbox', { name: 'Local Norte' }))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() => expect(backend.updated.payload).toBeDefined())
    expect(backend.updated.payload?.role_id).toBeUndefined()
    expect(backend.updated.payload?.location_ids).toEqual(['loc-1', 'loc-2'])
  })
})
