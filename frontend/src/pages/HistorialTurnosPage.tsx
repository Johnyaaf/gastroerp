import { useEffect, useMemo, useState } from 'react'
import { useActiveLocation } from '@/location/LocationContext'
import { listCashRegisters, listCashSessions } from '@/api/resources'
import type { CashSessionResponse } from '@/api/types'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useApiResource } from '@/hooks/useApiResource'
import { useUsuarioNames } from '@/hooks/useUsuarioNames'
import { CashSessionStatusBadge } from '@/components/ui/Badge'
import { Select } from '@/components/ui/Select'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { Button } from '@/components/ui/Button'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'
import { formatDateTime } from '@/lib/datetime'

const ESTADO_OPTIONS = [
  { value: '', label: 'Todos los estados' },
  { value: 'abierta', label: 'Abierta' },
  { value: 'cerrada', label: 'Cerrada' },
]

/**
 * Historial de turnos (09_FRONTEND_MODULE_03_SPEC.md §7.7, Bloque 3):
 * lista paginada de `cash_sessions`, simple, sin análisis cruzado (MVP ya
 * acordado en el spec). Vive en el panel administrativo, junto a "Cajas"
 * — es una consulta de solo lectura, no una acción del turno en curso
 * (eso vive en `/pos/turno`, ver `navigation.ts` para el razonamiento
 * completo de este placement).
 */
export function HistorialTurnosPage() {
  const { selectedLocationId } = useActiveLocation()
  const [estado, setEstado] = useState('')

  const registersResource = useApiResource(() => listCashRegisters({ limit: 200 }), true)
  const registerNameById = useMemo(
    () => new Map((registersResource.data?.items ?? []).map((r) => [r.id, r.nombre])),
    [registersResource.data],
  )

  const { items, total, page, pageSize, loading, error, onPageChange, reload } = usePaginatedResource(
    (params) =>
      listCashSessions({
        ...params,
        location_id: selectedLocationId ?? undefined,
        estado: estado || undefined,
      }),
    { enabled: true },
  )

  useEffect(() => {
    onPageChange(1)
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedLocationId, estado])

  const usuarioLabel = useUsuarioNames(items.map((s) => s.usuario_apertura_id))

  const columns: Column<CashSessionResponse>[] = [
    { key: 'caja', header: 'Caja', render: (row) => registerNameById.get(row.cash_register_id) ?? '—' },
    { key: 'apertura', header: 'Apertura', render: (row) => formatDateTime(row.abierta_en) },
    { key: 'usuario', header: 'Usuario', render: (row) => usuarioLabel(row.usuario_apertura_id) },
    { key: 'fondo_inicial', header: 'Fondo inicial', render: (row) => `$${row.fondo_inicial}` },
    {
      key: 'esperado',
      header: 'Esperado',
      render: (row) => (row.efectivo_esperado !== null ? `$${row.efectivo_esperado}` : '—'),
    },
    {
      key: 'contado',
      header: 'Contado',
      render: (row) => (row.efectivo_contado !== null ? `$${row.efectivo_contado}` : '—'),
    },
    {
      key: 'diferencia',
      header: 'Diferencia',
      render: (row) => (row.diferencia !== null ? `$${row.diferencia}` : '—'),
    },
    { key: 'estado', header: 'Estado', render: (row) => <CashSessionStatusBadge estado={row.estado} /> },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Turnos" description="Historial de turnos de caja del local activo." />

      <Select
        label="Estado"
        value={estado}
        onChange={(event) => setEstado(event.target.value)}
        options={ESTADO_OPTIONS}
        className="max-w-xs"
      />

      {loading && items.length === 0 && <LoadingState label="Cargando turnos…" />}

      {!loading && error && (
        <ErrorState
          description="No se pudieron cargar los turnos."
          action={
            <Button variant="secondary" onClick={reload}>
              Reintentar
            </Button>
          }
        />
      )}

      {!loading && !error && total === 0 && (
        <EmptyState
          title="Todavía no hay turnos en el historial"
          description="Los turnos aparecen acá una vez que se abren en este local."
        />
      )}

      {!loading && !error && total > 0 && (
        <DataTable
          columns={columns}
          rows={items}
          getRowKey={(row) => row.id}
          pagination={{ page, pageSize, totalItems: total, onPageChange }}
        />
      )}
    </div>
  )
}
