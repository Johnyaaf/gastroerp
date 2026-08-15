import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { PermissionRoute, ProtectedRoute } from './ProtectedRoute'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('./AuthContext', () => ({ useAuth: mockUseAuth }))

function renderAt(path: string, status: string, hasPermission?: (code: string) => boolean) {
  mockUseAuth.mockReturnValue({ status, hasPermission: hasPermission ?? (() => true) })

  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/login" element={<p>Pantalla de login</p>} />
        <Route path="/403" element={<p>Prohibido</p>} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <PermissionRoute permission="products.view">
                <p>Contenido protegido</p>
              </PermissionRoute>
            </ProtectedRoute>
          }
        />
      </Routes>
    </MemoryRouter>,
  )
}

describe('ProtectedRoute', () => {
  it('muestra un loader mientras la sesión está inicializando', () => {
    renderAt('/', 'initializing')
    expect(screen.getByText('Cargando sesión…')).toBeInTheDocument()
  })

  it('redirige a /login si no hay sesión', () => {
    renderAt('/', 'unauthenticated')
    expect(screen.getByText('Pantalla de login')).toBeInTheDocument()
  })

  it('muestra el contenido si hay sesión y el permiso requerido', () => {
    renderAt('/', 'authenticated', () => true)
    expect(screen.getByText('Contenido protegido')).toBeInTheDocument()
  })

  it('redirige a /403 si hay sesión pero falta el permiso de la ruta', () => {
    renderAt('/', 'authenticated', () => false)
    expect(screen.getByText('Prohibido')).toBeInTheDocument()
  })
})
