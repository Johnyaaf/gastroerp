import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { CancellationReasonResponse } from '@/api/types'
import { MotivosCancelacionPage } from './MotivosCancelacionPage'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const REASONS: CancellationReasonResponse[] = [
  { id: 'r1', codigo: 'producto_preparado_insumos_usados', nombre: 'Producto preparado / insumos utilizados' },
  { id: 'r2', codigo: 'insumos_recuperables', nombre: 'Producto cancelado pero insumos recuperables' },
  { id: 'r3', codigo: 'error_preparacion', nombre: 'Error de preparación' },
  { id: 'r4', codigo: 'otro', nombre: 'Otro' },
]

describe('MotivosCancelacionPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('lista los motivos (respuesta como array plano, no Page<T>) sin ningún botón de escritura', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(REASONS))

    render(<MotivosCancelacionPage />)

    await waitFor(() => expect(screen.getAllByText('Otro')).toHaveLength(2))
    expect(screen.getAllByText('Error de preparación')).toHaveLength(2)

    expect(screen.queryByRole('button', { name: /Nuevo/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Desactivar|Activar/ })).not.toBeInTheDocument()

    const calledUrl = new URL(String(fetchSpy.mock.calls[0]![0]))
    expect(calledUrl.pathname).toBe('/api/v1/cancellation-reasons')
  })

  it('muestra error con reintento si falla la carga', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('network down'))

    render(<MotivosCancelacionPage />)

    expect(await screen.findByText('No se pudieron cargar los motivos de cancelación.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
