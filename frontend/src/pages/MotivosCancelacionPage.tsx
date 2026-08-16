import { useEffect, useState } from 'react'
import { listCancellationReasons } from '@/api/resources'
import { ApiError } from '@/api/client'
import type { CancellationReasonResponse } from '@/api/types'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

/**
 * Pantalla Motivos de cancelación (05_FRONTEND_MODULE_01_SPEC.md §2.0):
 * catálogo de sistema, solo lectura para cualquier rol autenticado — sin
 * botón "Nuevo" ni acciones de edición, ver ninguna. `GET
 * /cancellation-reasons` devuelve un array plano (no el sobre `Page<T>`
 * habitual) porque son siempre 4 filas fijas — no hay nada que paginar.
 */
export function MotivosCancelacionPage() {
  const [state, setState] = useState<'loading' | 'error' | 'ready'>('loading')
  const [reasons, setReasons] = useState<CancellationReasonResponse[]>([])
  const [reloadToken, setReloadToken] = useState(0)

  useEffect(() => {
    let cancelled = false
    setState('loading')
    listCancellationReasons()
      .then((data) => {
        if (cancelled) return
        setReasons(data)
        setState('ready')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        void (error instanceof ApiError)
        setState('error')
      })
    return () => {
      cancelled = true
    }
  }, [reloadToken])

  const columns: Column<CancellationReasonResponse>[] = [
    { key: 'nombre', header: 'Nombre', render: (row) => row.nombre },
    { key: 'codigo', header: 'Código', render: (row) => row.codigo },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Motivos de cancelación"
        description="Catálogo del sistema — no editable desde la aplicación."
      />

      {state === 'loading' && <LoadingState label="Cargando motivos de cancelación…" />}

      {state === 'error' && (
        <ErrorState
          description="No se pudieron cargar los motivos de cancelación."
          action={
            <Button variant="secondary" onClick={() => setReloadToken((token) => token + 1)}>
              Reintentar
            </Button>
          }
        />
      )}

      {state === 'ready' && reasons.length === 0 && (
        <EmptyState title="No hay motivos de cancelación configurados" />
      )}

      {state === 'ready' && reasons.length > 0 && (
        <DataTable columns={columns} rows={reasons} getRowKey={(row) => row.id} />
      )}
    </div>
  )
}
