import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from './AuthContext'
import { getStoredRefreshToken } from './refreshTokenStorage'
import { getAccessToken, setAccessToken } from '@/api/tokenStore'
import { ApiError } from '@/api/client'
import { makeMe, makeTokens } from '@/test/fixtures'

const authApi = vi.hoisted(() => ({
  login: vi.fn(),
  getMe: vi.fn(),
  logoutRequest: vi.fn(),
  refreshAccessToken: vi.fn(),
}))

vi.mock('@/api/auth', () => authApi)

function TestConsumer() {
  const { status, me, isAuthenticated, hasPermission, hasAnyPermission, login, logout } = useAuth()
  return (
    <div>
      <p data-testid="status">{status}</p>
      <p data-testid="authenticated">{String(isAuthenticated)}</p>
      <p data-testid="user-name">{me?.user.nombre ?? ''}</p>
      <p data-testid="has-users-create">{String(hasPermission('users.create'))}</p>
      <p data-testid="has-any-orders">
        {String(hasAnyPermission(['orders.create', 'orders.view']))}
      </p>
      <button onClick={() => void login('ana@test.com', 'secret123')}>login</button>
      <button onClick={() => void logout()}>logout</button>
    </div>
  )
}

describe('AuthContext', () => {
  beforeEach(() => {
    localStorage.clear()
    setAccessToken(null)
    authApi.login.mockReset()
    authApi.getMe.mockReset()
    authApi.logoutRequest.mockReset()
    authApi.refreshAccessToken.mockReset()
  })

  afterEach(() => {
    localStorage.clear()
    setAccessToken(null)
  })

  it('arranca como no autenticado cuando no hay refresh token guardado', async () => {
    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    expect(screen.getByTestId('authenticated')).toHaveTextContent('false')
  })

  it('login exitoso guarda el access token en memoria y el refresh token en localStorage', async () => {
    authApi.login.mockResolvedValue(makeTokens())
    authApi.getMe.mockResolvedValue(makeMe())
    const user = userEvent.setup()

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))

    await user.click(screen.getByText('login'))

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    expect(screen.getByTestId('user-name')).toHaveTextContent('Ana Admin')
    expect(screen.getByTestId('has-users-create')).toHaveTextContent('true')
    expect(getAccessToken()).toBe('access-token-abc')
    expect(getStoredRefreshToken()).toBe('refresh-token-xyz')
  })

  it('al montar con un refresh token guardado, lo canjea antes de mostrar contenido protegido', async () => {
    localStorage.setItem('gastroerp.refresh_token', 'stored-refresh-token')
    authApi.refreshAccessToken.mockResolvedValue(makeTokens({ access_token: 'new-access' }))
    authApi.getMe.mockResolvedValue(makeMe())

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )

    expect(screen.getByTestId('status')).toHaveTextContent('initializing')

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))
    expect(authApi.refreshAccessToken).toHaveBeenCalledWith('stored-refresh-token')
    expect(getAccessToken()).toBe('new-access')
  })

  it('si el refresh guardado es inválido, termina no autenticado y limpia el storage', async () => {
    localStorage.setItem('gastroerp.refresh_token', 'expired-token')
    authApi.refreshAccessToken.mockRejectedValue(new ApiError(401, null, 'Refresh token inválido o expirado'))

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    expect(getStoredRefreshToken()).toBeNull()
  })

  it('logout limpia el access token, el refresh token y avisa al backend', async () => {
    authApi.login.mockResolvedValue(makeTokens())
    authApi.getMe.mockResolvedValue(makeMe())
    authApi.logoutRequest.mockResolvedValue(undefined)
    const user = userEvent.setup()

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    await user.click(screen.getByText('login'))
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('authenticated'))

    await user.click(screen.getByText('logout'))

    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    expect(getAccessToken()).toBeNull()
    expect(getStoredRefreshToken()).toBeNull()
    expect(authApi.logoutRequest).toHaveBeenCalledWith('refresh-token-xyz')
  })

  it('hasPermission refleja exactamente los permisos devueltos por /auth/me, sin lista propia', async () => {
    authApi.login.mockResolvedValue(makeTokens())
    authApi.getMe.mockResolvedValue(makeMe({ permissions: ['products.view'] }))
    const user = userEvent.setup()

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    await act(async () => {
      await user.click(screen.getByText('login'))
    })

    await waitFor(() => expect(screen.getByTestId('has-users-create')).toHaveTextContent('false'))
  })

  it('hasAnyPermission es true si tiene AL MENOS UNO de los códigos dados (OR)', async () => {
    authApi.login.mockResolvedValue(makeTokens())
    authApi.getMe.mockResolvedValue(makeMe({ permissions: ['orders.view'] }))
    const user = userEvent.setup()

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    await act(async () => {
      await user.click(screen.getByText('login'))
    })

    await waitFor(() => expect(screen.getByTestId('has-any-orders')).toHaveTextContent('true'))
  })

  it('hasAnyPermission es false si no tiene NINGUNO de los códigos dados', async () => {
    authApi.login.mockResolvedValue(makeTokens())
    authApi.getMe.mockResolvedValue(makeMe({ permissions: ['products.view'] }))
    const user = userEvent.setup()

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>,
    )
    await waitFor(() => expect(screen.getByTestId('status')).toHaveTextContent('unauthenticated'))
    await act(async () => {
      await user.click(screen.getByText('login'))
    })

    await waitFor(() => expect(screen.getByTestId('has-any-orders')).toHaveTextContent('false'))
  })
})
