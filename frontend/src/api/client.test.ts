import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiRequest, ApiError, setUnauthorizedHandler } from './client'
import { setAccessToken } from './tokenStore'

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('apiRequest', () => {
  beforeEach(() => {
    setAccessToken(null)
    setUnauthorizedHandler(null)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setAccessToken(null)
    setUnauthorizedHandler(null)
  })

  it('adjunta el Authorization header cuando hay un access token', async () => {
    setAccessToken('token-123')
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await apiRequest('/auth/me')

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer token-123')
  })

  it('lanza ApiError con el detail del backend cuando la respuesta no es ok', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(422, { detail: 'El SKU ya existe' }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(apiRequest('/products', { method: 'POST', body: {} })).rejects.toMatchObject({
      status: 422,
      message: 'El SKU ya existe',
    })
  })

  it('en un 401 intenta refrescar una vez y reintenta la request original', async () => {
    let call = 0
    const fetchMock = vi.fn().mockImplementation(() => {
      call += 1
      if (call === 1) return Promise.resolve(jsonResponse(401, { detail: 'No autenticado' }))
      return Promise.resolve(jsonResponse(200, { ok: true }))
    })
    vi.stubGlobal('fetch', fetchMock)

    const unauthorizedHandler = vi.fn().mockResolvedValue(true)
    setUnauthorizedHandler(unauthorizedHandler)

    const result = await apiRequest('/auth/me')

    expect(unauthorizedHandler).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(result).toEqual({ ok: true })
  })

  it('si el refresh falla, no reintenta y propaga el error 401 original', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(401, { detail: 'No autenticado' }))
    vi.stubGlobal('fetch', fetchMock)
    setUnauthorizedHandler(vi.fn().mockResolvedValue(false))

    await expect(apiRequest('/auth/me')).rejects.toBeInstanceOf(ApiError)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('no dispara el handler de 401 en requests marcadas auth:false', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(401, { detail: 'Credenciales inválidas' }))
    vi.stubGlobal('fetch', fetchMock)
    const unauthorizedHandler = vi.fn()
    setUnauthorizedHandler(unauthorizedHandler)

    await expect(
      apiRequest('/auth/login', { method: 'POST', body: {}, auth: false }),
    ).rejects.toBeInstanceOf(ApiError)
    expect(unauthorizedHandler).not.toHaveBeenCalled()
  })
})
