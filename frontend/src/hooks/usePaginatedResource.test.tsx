import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { listLocations } from '@/api/resources'
import type { LocationResponse, Page } from '@/api/types'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { usePaginatedResource } from './usePaginatedResource'

/**
 * Prueba el ciclo COMPLETO de punta a punta: `DataTable` <- `usePaginatedResource`
 * <- `listLocations` (api/resources.ts, real) <- `apiRequest` (api/client.ts,
 * real, con Authorization real) <- `fetch`. Lo único no-real es la respuesta
 * de red en sí (no hay forma de crear una empresa/usuario reales sin
 * sembrar la base de datos directamente — el backend no expone un endpoint
 * público de registro; ver informe). El payload que devuelve el mock replica
 * exactamente el sobre `Page<LocationResponse>` que produce el backend real
 * (backend/gastroerp/api/v1/locations.py), incluyendo paginación real por
 * `limit`/`offset` en el propio mock (dos páginas distintas, no la misma
 * lista repetida).
 */

const ALL_LOCATIONS: LocationResponse[] = [
  { id: 'loc-1', company_id: 'c1', nombre: 'Local Centro', direccion: null, moneda: 'CLP', zona_horaria: 'America/Santiago', activo: true },
  { id: 'loc-2', company_id: 'c1', nombre: 'Local Norte', direccion: null, moneda: 'CLP', zona_horaria: 'America/Santiago', activo: true },
  { id: 'loc-3', company_id: 'c1', nombre: 'Local Sur', direccion: null, moneda: 'CLP', zona_horaria: 'America/Santiago', activo: true },
]

function columns(): Column<LocationResponse>[] {
  return [{ key: 'nombre', header: 'Nombre', render: (row) => row.nombre }]
}

function LocationsTable() {
  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    listLocations,
    { enabled: true, pageSize: 2 },
  )

  if (loading && items.length === 0) return <p>Cargando…</p>
  if (error) return <p>Error</p>

  return (
    <div>
      <button onClick={reload}>recargar</button>
      <DataTable
        columns={columns()}
        rows={items}
        getRowKey={(row) => row.id}
        pagination={{ page, pageSize, totalItems: total, onPageChange }}
      />
    </div>
  )
}

describe('usePaginatedResource + DataTable — wireo real de punta a punta', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('pide limit/offset reales, adjunta el token real, y pagina con datos reales del sobre items/total', async () => {
    setAccessToken('token-de-prueba')

    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
      const url = new URL(String(input))
      expect(url.pathname).toBe('/api/v1/locations')

      const limit = Number(url.searchParams.get('limit'))
      const offset = Number(url.searchParams.get('offset'))
      const items = ALL_LOCATIONS.slice(offset, offset + limit)
      const body: Page<LocationResponse> = { items, total: ALL_LOCATIONS.length }

      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })

    const user = userEvent.setup()
    render(<LocationsTable />)

    // DataTable dibuja tabla (desktop) y lista de tarjetas (móvil) a la vez
    // (ver DataTable.tsx) — por eso cada nombre aparece dos veces.
    await waitFor(() => expect(screen.getAllByText('Local Centro')).toHaveLength(2))
    expect(screen.getAllByText('Local Norte')).toHaveLength(2)
    expect(screen.queryByText('Local Sur')).not.toBeInTheDocument()
    expect(screen.getByText('Página 1 de 2')).toBeInTheDocument()

    // Se envió el limit/offset correctos y el Authorization real (no simulado a mano).
    const firstRequestHeaders = fetchSpy.mock.calls[0]![1]?.headers as Record<string, string>
    expect(firstRequestHeaders.Authorization).toBe('Bearer token-de-prueba')
    const firstUrl = new URL(String(fetchSpy.mock.calls[0]![0]))
    expect(firstUrl.searchParams.get('limit')).toBe('2')
    expect(firstUrl.searchParams.get('offset')).toBe('0')

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }))

    await waitFor(() => expect(screen.getAllByText('Local Sur')).toHaveLength(2))
    expect(screen.queryByText('Local Centro')).not.toBeInTheDocument()
    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument()

    const secondUrl = new URL(String(fetchSpy.mock.calls[1]![0]))
    expect(secondUrl.searchParams.get('offset')).toBe('2')
  })

  it('un total menor a pageSize no muestra pie de paginación innecesario en la página única', async () => {
    setAccessToken('token-de-prueba')
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => {
      const body: Page<LocationResponse> = { items: [ALL_LOCATIONS[0]!], total: 1 }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })

    render(<LocationsTable />)

    await waitFor(() => expect(screen.getAllByText('Local Centro')).toHaveLength(2))
    expect(screen.getByText('Página 1 de 1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Página siguiente' })).toBeDisabled()
  })

  it('reload() repite el fetch de la página actual (para refrescar tras mutar una fila, o reintentar)', async () => {
    setAccessToken('token-de-prueba')
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => {
      const body: Page<LocationResponse> = { items: [ALL_LOCATIONS[0]!, ALL_LOCATIONS[1]!], total: 2 }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })

    const user = userEvent.setup()
    render(<LocationsTable />)

    await waitFor(() => expect(screen.getAllByText('Local Centro')).toHaveLength(2))
    expect(fetchSpy).toHaveBeenCalledTimes(1)

    await user.click(screen.getByText('recargar'))

    await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(2))
  })
})
