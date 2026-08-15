import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { LoginPage } from './LoginPage'
import { ApiError } from '@/api/client'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function renderLoginPage() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <LoginPage />
    </MemoryRouter>,
  )
}

describe('LoginPage', () => {
  it('muestra un error de validación si se envía el formulario vacío', async () => {
    const login = vi.fn()
    mockUseAuth.mockReturnValue({ login, isAuthenticated: false, status: 'unauthenticated' })
    const user = userEvent.setup()

    renderLoginPage()
    await user.click(screen.getByRole('button', { name: 'Ingresar' }))

    expect(await screen.findByText('Ingresa tu email y contraseña.')).toBeInTheDocument()
    expect(login).not.toHaveBeenCalled()
  })

  it('llama a login con las credenciales ingresadas', async () => {
    const login = vi.fn().mockResolvedValue(undefined)
    mockUseAuth.mockReturnValue({ login, isAuthenticated: false, status: 'unauthenticated' })
    const user = userEvent.setup()

    renderLoginPage()
    await user.type(screen.getByLabelText('Email'), 'ana@test.com')
    await user.type(screen.getByLabelText('Contraseña'), 'secret123')
    await user.click(screen.getByRole('button', { name: 'Ingresar' }))

    expect(login).toHaveBeenCalledWith('ana@test.com', 'secret123')
  })

  it('muestra el mensaje de error genérico cuando el backend rechaza las credenciales', async () => {
    const login = vi.fn().mockRejectedValue(new ApiError(401, null, 'Credenciales inválidas'))
    mockUseAuth.mockReturnValue({ login, isAuthenticated: false, status: 'unauthenticated' })
    const user = userEvent.setup()

    renderLoginPage()
    await user.type(screen.getByLabelText('Email'), 'ana@test.com')
    await user.type(screen.getByLabelText('Contraseña'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Ingresar' }))

    expect(await screen.findByText('Credenciales inválidas')).toBeInTheDocument()
  })

  it('muestra un mensaje específico de rate limiting en un 429', async () => {
    const login = vi.fn().mockRejectedValue(new ApiError(429, null, 'Demasiados intentos'))
    mockUseAuth.mockReturnValue({ login, isAuthenticated: false, status: 'unauthenticated' })
    const user = userEvent.setup()

    renderLoginPage()
    await user.type(screen.getByLabelText('Email'), 'ana@test.com')
    await user.type(screen.getByLabelText('Contraseña'), 'secret123')
    await user.click(screen.getByRole('button', { name: 'Ingresar' }))

    expect(
      await screen.findByText('Demasiados intentos fallidos. Intenta nuevamente en unos minutos.'),
    ).toBeInTheDocument()
  })

  it('redirige si ya hay una sesión activa', () => {
    mockUseAuth.mockReturnValue({ login: vi.fn(), isAuthenticated: true, status: 'authenticated' })

    renderLoginPage()

    expect(screen.queryByRole('button', { name: 'Ingresar' })).not.toBeInTheDocument()
  })
})
