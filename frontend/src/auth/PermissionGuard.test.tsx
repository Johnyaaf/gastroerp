import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PermissionGuard } from './PermissionGuard'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('./AuthContext', () => ({ useAuth: mockUseAuth }))

describe('PermissionGuard', () => {
  it('renderiza los children cuando el usuario tiene el permiso', () => {
    mockUseAuth.mockReturnValue({ hasPermission: (code: string) => code === 'products.manage' })

    render(
      <PermissionGuard permission="products.manage">
        <button>Crear producto</button>
      </PermissionGuard>,
    )

    expect(screen.getByText('Crear producto')).toBeInTheDocument()
  })

  it('no renderiza los children cuando el usuario NO tiene el permiso', () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => false })

    render(
      <PermissionGuard permission="products.manage">
        <button>Crear producto</button>
      </PermissionGuard>,
    )

    expect(screen.queryByText('Crear producto')).not.toBeInTheDocument()
  })

  it('renderiza el fallback cuando se provee y el usuario no tiene el permiso', () => {
    mockUseAuth.mockReturnValue({ hasPermission: () => false })

    render(
      <PermissionGuard permission="products.manage" fallback={<span>Solo lectura</span>}>
        <button>Crear producto</button>
      </PermissionGuard>,
    )

    expect(screen.getByText('Solo lectura')).toBeInTheDocument()
    expect(screen.queryByText('Crear producto')).not.toBeInTheDocument()
  })
})
