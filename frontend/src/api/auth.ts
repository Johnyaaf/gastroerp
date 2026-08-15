import { apiRequest } from './client'
import type { MeResponse, TokenResponse } from './types'

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body: { email, password },
    auth: false,
  })
}

export function refreshAccessToken(refresh_token: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/refresh', {
    method: 'POST',
    body: { refresh_token },
    auth: false,
  })
}

export function logoutRequest(refresh_token: string): Promise<void> {
  return apiRequest<void>('/auth/logout', {
    method: 'POST',
    body: { refresh_token },
    auth: false,
  })
}

export function getMe(): Promise<MeResponse> {
  return apiRequest<MeResponse>('/auth/me', { method: 'GET' })
}
