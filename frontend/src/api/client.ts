import { getAccessToken } from './tokenStore'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown, message?: string) {
    super(message ?? `Error de API (${status})`)
    this.status = status
    this.detail = detail
    this.name = 'ApiError'
  }
}

/**
 * Se ejecuta cuando una request autenticada recibe 401. Lo configura
 * AuthContext (intenta un refresh) — este módulo no sabe nada de React ni
 * de cómo se resuelve el refresh, solo que devuelve true/false.
 */
type UnauthorizedHandler = () => Promise<boolean>
let unauthorizedHandler: UnauthorizedHandler | null = null

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE' | 'PUT'
  body?: unknown
  /** Adjunta el access token si existe. Default true. */
  auth?: boolean
  signal?: AbortSignal
}

function extractDetailMessage(data: unknown): string | undefined {
  if (data && typeof data === 'object' && 'detail' in data) {
    const detail = (data as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
  }
  return undefined
}

async function rawRequest<T>(path: string, options: RequestOptions): Promise<T> {
  const { method = 'GET', body, auth = true, signal } = options
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }

  if (auth) {
    const token = getAccessToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  })

  if (response.status === 204) {
    return undefined as T
  }

  const text = await response.text()
  let data: unknown
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = text
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, data, extractDetailMessage(data))
  }

  return data as T
}

/**
 * Punto de entrada único para llamar al backend. En un 401 de una request
 * autenticada, intenta refrescar la sesión una vez (vía el handler que
 * registra AuthContext) y reintenta la request original — así una llamada
 * de pantalla no falla solo porque el access token venció mientras el
 * usuario trabajaba.
 */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { auth = true } = options
  try {
    return await rawRequest<T>(path, options)
  } catch (error) {
    if (auth && error instanceof ApiError && error.status === 401 && unauthorizedHandler) {
      const recovered = await unauthorizedHandler()
      if (recovered) {
        return await rawRequest<T>(path, options)
      }
    }
    throw error
  }
}
