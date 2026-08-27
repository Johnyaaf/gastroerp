import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useUsuarioNames } from './useUsuarioNames'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

const mockGetUser = vi.hoisted(() => vi.fn())
vi.mock('@/api/resources', () => ({ getUser: mockGetUser }))

describe('useUsuarioNames', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('resuelve el propio id sin llamar a la red', () => {
    mockUseAuth.mockReturnValue({
      me: { user: { id: 'me-1', nombre: 'Yo Misma' } },
      hasPermission: () => true,
    })
    const { result } = renderHook(() => useUsuarioNames(['me-1']))

    expect(result.current('me-1')).toBe('Yo Misma')
    expect(mockGetUser).not.toHaveBeenCalled()
  })

  it('con users.view: resuelve otros ids vía getUser', async () => {
    mockUseAuth.mockReturnValue({
      me: { user: { id: 'me-1', nombre: 'Yo Misma' } },
      hasPermission: () => true,
    })
    mockGetUser.mockResolvedValue({ id: 'otro-1', nombre: 'Otra Persona' })

    const { result } = renderHook(() => useUsuarioNames(['otro-1']))
    expect(result.current('otro-1')).toBe('Usuario otro-1')

    await waitFor(() => expect(result.current('otro-1')).toBe('Otra Persona'))
    expect(mockGetUser).toHaveBeenCalledWith('otro-1')
  })

  it('sin users.view (ej. CAJERO/GARZÓN): no intenta el fetch, muestra id corto', async () => {
    mockUseAuth.mockReturnValue({
      me: { user: { id: 'me-1', nombre: 'Yo Misma' } },
      hasPermission: () => false,
    })

    const { result } = renderHook(() => useUsuarioNames(['otro-12345678']))

    expect(result.current('otro-12345678')).toBe('Usuario otro-123')
    expect(mockGetUser).not.toHaveBeenCalled()
  })

  it('getUser que falla (403 inesperado): degrada al id corto sin romper', async () => {
    mockUseAuth.mockReturnValue({
      me: { user: { id: 'me-1', nombre: 'Yo Misma' } },
      hasPermission: () => true,
    })
    mockGetUser.mockRejectedValue(new Error('403'))

    const { result } = renderHook(() => useUsuarioNames(['otro-1']))

    await waitFor(() => expect(mockGetUser).toHaveBeenCalled())
    expect(result.current('otro-1')).toBe('Usuario otro-1')
  })
})
