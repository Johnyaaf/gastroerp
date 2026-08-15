import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { Page, RoleResponse } from '@/api/types'
import { PERMISSIONS_CATALOG } from '@/lib/permissions'
import { RolesPage } from './RolesPage'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderPage() {
  return render(
    <ToastProvider>
      <RolesPage />
    </ToastProvider>,
  )
}

const ROLE_ADMIN: RoleResponse = { id: 'role-admin', company_id: 'c1', code: 'ADMIN', nombre: 'Administrador' }
const ROLE_GERENTE: RoleResponse = { id: 'role-gerente', company_id: 'c1', code: 'GERENTE', nombre: 'Gerente' }

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function mockBackend(gerentePermissions: string[]) {
  const state = { gerentePermissions: [...gerentePermissions] }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'

    if (url.pathname === '/api/v1/roles' && method === 'GET') {
      const body: Page<RoleResponse> = { items: [ROLE_ADMIN, ROLE_GERENTE], total: 2 }
      return jsonResponse(body)
    }
    if (url.pathname === '/api/v1/roles/role-admin/permissions' && method === 'GET') {
      return jsonResponse({ permissions: PERMISSIONS_CATALOG.map((p) => p.code) })
    }
    if (url.pathname === '/api/v1/roles/role-gerente/permissions' && method === 'GET') {
      return jsonResponse({ permissions: state.gerentePermissions })
    }
    if (url.pathname === '/api/v1/roles/role-gerente/permissions' && method === 'PATCH') {
      const payload = JSON.parse(String(init?.body)) as { permissions: string[] }
      state.gerentePermissions = payload.permissions
      return jsonResponse({ permissions: state.gerentePermissions })
    }

    throw new Error(`Ruta no mockeada: ${method} ${url.pathname}`)
  })

  return state
}

describe('RolesPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista los roles y pide seleccionar uno antes de mostrar la matriz', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend(['locations.view'])

    renderPage()

    await waitFor(() => expect(screen.getByText('Administrador')).toBeInTheDocument())
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    expect(screen.getByText('Selecciona un rol para ver su matriz de permisos.')).toBeInTheDocument()
  })

  it('ADMIN se muestra con todos los checkboxes marcados y deshabilitados, sin botón Guardar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    mockBackend(['locations.view'])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Administrador')).toBeInTheDocument())
    await user.click(screen.getByText('Administrador'))

    await waitFor(() => expect(screen.getByText('ADMIN siempre tiene todos los permisos, no editable.')).toBeInTheDocument())
    const checkboxes = screen.getAllByRole('checkbox') as HTMLInputElement[]
    expect(checkboxes).toHaveLength(PERMISSIONS_CATALOG.length)
    expect(checkboxes.every((c) => c.checked)).toBe(true)
    expect(checkboxes.every((c) => c.disabled)).toBe(true)
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).not.toBeInTheDocument()
  })

  it('GERENTE sin roles.manage_permissions ve la matriz de cualquier rol en solo lectura, sin botón Guardar', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'roles.view' })
    mockBackend(['locations.view', 'tables.view'])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Gerente')).toBeInTheDocument())
    await user.click(screen.getByText('Gerente'))

    await waitFor(() => expect(screen.getByText(/Solo lectura/)).toBeInTheDocument())
    const checkboxes = screen.getAllByRole('checkbox') as HTMLInputElement[]
    expect(checkboxes.every((c) => c.disabled)).toBe(true)
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).not.toBeInTheDocument()
  })

  it('guardar cambios de permisos pasa por ConfirmDialog mencionando el rol, y el toast avisa que aplica de inmediato', async () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => true })
    const backend = mockBackend(['locations.view'])
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByText('Gerente')).toBeInTheDocument())
    await user.click(screen.getByText('Gerente'))
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Ver mesas de un local/ })).toBeInTheDocument())

    const saveButton = screen.getByRole('button', { name: 'Guardar cambios' })
    expect(saveButton).toBeDisabled()

    await user.click(screen.getByRole('checkbox', { name: /Ver mesas de un local/ }))
    expect(saveButton).not.toBeDisabled()

    await user.click(saveButton)

    const dialog = await screen.findByRole('dialog', { name: 'Guardar cambios de permisos' })
    expect(within(dialog).getByText(/¿Confirmas cambiar los permisos del rol Gerente\?/)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Guardar cambios' }))

    await waitFor(() =>
      expect(backend.gerentePermissions.sort()).toEqual(['locations.view', 'tables.view'].sort()),
    )
    expect(
      await screen.findByText(/aplican de inmediato a los usuarios con este rol, incluso si ya tienen sesión iniciada/),
    ).toBeInTheDocument()
  })
})
