import type { MeResponse, TokenResponse } from '@/api/types'

export function makeMe(overrides: Partial<MeResponse> = {}): MeResponse {
  return {
    user: { id: 'user-1', nombre: 'Ana Admin', email: 'ana@test.com', activo: true },
    company: { id: 'company-1', razon_social: 'Restaurante Test' },
    role: { id: 'role-1', code: 'ADMIN', nombre: 'Administrador' },
    locations: [{ id: 'loc-1', nombre: 'Local Centro' }],
    is_admin: true,
    permissions: ['users.view', 'users.create', 'products.view'],
    ...overrides,
  }
}

export function makeTokens(overrides: Partial<TokenResponse> = {}): TokenResponse {
  return {
    access_token: 'access-token-abc',
    refresh_token: 'refresh-token-xyz',
    token_type: 'bearer',
    ...overrides,
  }
}
