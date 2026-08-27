import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { ApiError } from '@/api/client'
import {
  closeCashSession,
  createCashMovement,
  listCashMovements,
  listCashRegisters,
  listCashSessionPayments,
} from '@/api/resources'
import type { CashMovementResponse, CashSessionResponse, PaymentResponse } from '@/api/types'
import { useCashSession } from './CashSessionContext'
import { useApiResource } from '@/hooks/useApiResource'
import { usePaginatedResource } from '@/hooks/usePaginatedResource'
import { useUsuarioNames } from '@/hooks/useUsuarioNames'
import { useToast } from '@/components/ui/Toast'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { Modal } from '@/components/ui/Modal'
import { SummaryRow } from '@/components/ui/SummaryRow'
import { Card, CardBody, CardHeader } from '@/components/ui/Card'
import { PageHeader } from '@/components/layout/PageHeader'
import { DataTable, type Column } from '@/components/ui/DataTable'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'
import { formatDateTime } from '@/lib/datetime'
import { sumMoney } from '@/lib/money'

/** Techo del fetch de resumen de pagos (§7.6: "no un resumen ciego") — no
 * expone paginación, es aparte de la tabla paginada de abajo, para poder
 * sumar propina/total sobre TODOS los pagos del turno y no solo la página
 * visible. 200 es el máximo que el backend permite por página; un turno
 * real de un solo cajero no debería acercarse a ese volumen. */
const PAYMENTS_SUMMARY_LIMIT = 200

const MOVEMENT_TYPE_LABELS: Record<string, string> = { ingreso: 'Ingreso', egreso: 'Egreso', retiro: 'Retiro' }
const MOVEMENT_TYPE_TONES: Record<string, 'success' | 'warning' | 'danger' | 'neutral'> = {
  ingreso: 'success',
  egreso: 'warning',
  retiro: 'danger',
}

function MovementTypeBadge({ tipo }: { tipo: string }) {
  return <Badge tone={MOVEMENT_TYPE_TONES[tipo] ?? 'neutral'}>{MOVEMENT_TYPE_LABELS[tipo] ?? tipo}</Badge>
}

/**
 * Turno actual (09_FRONTEND_MODULE_03_SPEC.md §7.5/§7.6, Bloque 3): pagos y
 * movimientos del turno en curso, siempre visibles en esta misma pantalla
 * (no ocultos detrás del flujo de cierre) — así "Cerrar turno" satisface
 * "mostrar el desglose real antes de confirmar, no un resumen ciego" sin
 * duplicar las listas dentro del modal de cierre. `efectivo_esperado`/
 * `diferencia` solo se muestran tras la respuesta real de
 * `POST /cash-sessions/{id}/close` — nunca calculados acá.
 */
export function TurnoPosPage() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const cashSession = useCashSession()
  const canManageMovements = hasPermission('cash_sessions.manage_movements')
  const canClose = hasPermission('cash_sessions.close')

  const session = cashSession.openSession

  const registersResource = useApiResource(() => listCashRegisters({ limit: 200 }), session !== null)
  const cajaNombre = useMemo(() => {
    if (!session) return '—'
    return registersResource.data?.items.find((r) => r.id === session.cash_register_id)?.nombre ?? '—'
  }, [registersResource.data, session])

  // `session!`: los tres hooks de abajo solo se habilitan (`enabled`) cuando
  // `session` no es null — la aserción es segura, TS no puede verlo a
  // través de `enabled`.
  const movementsResource = usePaginatedResource<CashMovementResponse>(
    (params) => listCashMovements(session!.id, params),
    { enabled: session !== null },
  )
  const paymentsResource = usePaginatedResource<PaymentResponse>(
    (params) => listCashSessionPayments(session!.id, params),
    { enabled: session !== null },
  )
  const paymentsSummaryResource = useApiResource(
    () => listCashSessionPayments(session!.id, { limit: PAYMENTS_SUMMARY_LIMIT }),
    session !== null,
  )

  const usuarioLabel = useUsuarioNames([
    ...movementsResource.items.map((m) => m.usuario_id),
    ...(session ? [session.usuario_apertura_id] : []),
  ])

  const [movementModalOpen, setMovementModalOpen] = useState(false)
  const [closeModalOpen, setCloseModalOpen] = useState(false)

  if (!session) {
    return (
      <EmptyState
        title="No hay un turno abierto"
        description="Esta pantalla solo está disponible mientras hay un turno de caja abierto."
      />
    )
  }

  const activePayments = paymentsSummaryResource.data?.items.filter((p) => !p.anulado) ?? []
  const totalPagado = paymentsSummaryResource.data ? sumMoney(activePayments.map((p) => p.monto)) : null
  const totalPropina = paymentsSummaryResource.data ? sumMoney(activePayments.map((p) => p.propina)) : null
  const summaryIncomplete = (paymentsSummaryResource.data?.total ?? 0) > PAYMENTS_SUMMARY_LIMIT

  const movementColumns: Column<CashMovementResponse>[] = [
    { key: 'tipo', header: 'Tipo', render: (row) => <MovementTypeBadge tipo={row.tipo} /> },
    { key: 'monto', header: 'Monto', render: (row) => `$${row.monto}` },
    { key: 'motivo', header: 'Motivo', render: (row) => row.motivo },
    { key: 'usuario', header: 'Usuario', render: (row) => usuarioLabel(row.usuario_id) },
    { key: 'fecha', header: 'Fecha', render: (row) => formatDateTime(row.created_at) },
  ]

  const paymentColumns: Column<PaymentResponse>[] = [
    { key: 'monto', header: 'Monto', render: (row) => `$${row.monto}` },
    { key: 'propina', header: 'Propina', render: (row) => `$${row.propina}` },
    {
      key: 'estado',
      header: 'Estado',
      render: (row) => <Badge tone={row.anulado ? 'danger' : 'success'}>{row.anulado ? 'Anulado' : 'Activo'}</Badge>,
    },
    { key: 'fecha', header: 'Fecha', render: (row) => formatDateTime(row.created_at) },
  ]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Turno actual"
        description={`Caja ${cajaNombre} · Abierto ${formatDateTime(session.abierta_en)} · Abrió ${usuarioLabel(session.usuario_apertura_id)}`}
        action={
          canClose && (
            <Button type="button" variant="danger" onClick={() => setCloseModalOpen(true)}>
              Cerrar turno
            </Button>
          )
        }
      />

      <Card>
        <CardHeader title="Resumen" />
        <CardBody>
          <div className="flex flex-col gap-1 text-sm">
            <SummaryRow label="Fondo inicial" value={`$${session.fondo_inicial}`} />
            <SummaryRow label="Pagos registrados" value={totalPagado !== null ? `$${totalPagado}` : '—'} />
            <SummaryRow
              label="Propina (informativo, no afecta el arqueo)"
              value={totalPropina !== null ? `$${totalPropina}` : '—'}
              muted
            />
          </div>
          {summaryIncomplete && (
            <p className="mt-2 text-xs text-warning-700">
              Este resumen solo considera los primeros {PAYMENTS_SUMMARY_LIMIT} pagos del turno.
            </p>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Pagos del turno" />
        <CardBody>
          {paymentsResource.loading && paymentsResource.items.length === 0 && (
            <LoadingState label="Cargando pagos…" />
          )}
          {!paymentsResource.loading && paymentsResource.error && (
            <ErrorState
              description="No se pudieron cargar los pagos del turno."
              action={
                <Button variant="secondary" onClick={paymentsResource.reload}>
                  Reintentar
                </Button>
              }
            />
          )}
          {!paymentsResource.loading && !paymentsResource.error && (
            <DataTable
              columns={paymentColumns}
              rows={paymentsResource.items}
              getRowKey={(row) => row.id}
              emptyMessage="Todavía no hay pagos en este turno."
              pagination={{
                page: paymentsResource.page,
                pageSize: paymentsResource.pageSize,
                totalItems: paymentsResource.total,
                onPageChange: paymentsResource.onPageChange,
              }}
            />
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Movimientos"
          action={
            canManageMovements && (
              <Button type="button" size="sm" onClick={() => setMovementModalOpen(true)}>
                Agregar movimiento
              </Button>
            )
          }
        />
        <CardBody>
          {movementsResource.loading && movementsResource.items.length === 0 && (
            <LoadingState label="Cargando movimientos…" />
          )}
          {!movementsResource.loading && movementsResource.error && (
            <ErrorState
              description="No se pudieron cargar los movimientos del turno."
              action={
                <Button variant="secondary" onClick={movementsResource.reload}>
                  Reintentar
                </Button>
              }
            />
          )}
          {!movementsResource.loading && !movementsResource.error && (
            <DataTable
              columns={movementColumns}
              rows={movementsResource.items}
              getRowKey={(row) => row.id}
              emptyMessage="Todavía no hay movimientos en este turno."
              pagination={{
                page: movementsResource.page,
                pageSize: movementsResource.pageSize,
                totalItems: movementsResource.total,
                onPageChange: movementsResource.onPageChange,
              }}
            />
          )}
        </CardBody>
      </Card>

      <AddMovementModal
        open={movementModalOpen}
        cashSessionId={session.id}
        onClose={() => setMovementModalOpen(false)}
        onCreated={() => {
          movementsResource.reload()
          toast.success('Movimiento registrado.')
        }}
      />

      <CloseTurnoModal
        open={closeModalOpen}
        cashSessionId={session.id}
        onClose={() => setCloseModalOpen(false)}
        onClosed={() => {
          cashSession.reload()
          navigate('/pos')
        }}
      />
    </div>
  )
}

function AddMovementModal({
  open,
  cashSessionId,
  onClose,
  onCreated,
}: {
  open: boolean
  cashSessionId: string
  onClose: () => void
  onCreated: () => void
}) {
  const [tipo, setTipo] = useState<'ingreso' | 'egreso' | 'retiro'>('ingreso')
  const [monto, setMonto] = useState('')
  const [motivo, setMotivo] = useState('')
  const [montoError, setMontoError] = useState<string | undefined>(undefined)
  const [motivoError, setMotivoError] = useState<string | undefined>(undefined)
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setTipo('ingreso')
    setMonto('')
    setMotivo('')
    setMontoError(undefined)
    setMotivoError(undefined)
    setFormError(null)
  }, [open])

  if (!open) return null

  function handleClose() {
    if (saving) return
    onClose()
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const montoNum = Number(monto)
    const montoValid = monto.trim() && Number.isFinite(montoNum) && montoNum > 0
    setMontoError(montoValid ? undefined : 'El monto debe ser mayor a 0')

    const motivoValid = motivo.trim().length > 0
    setMotivoError(motivoValid ? undefined : 'El motivo es obligatorio')

    if (!montoValid || !motivoValid) return

    setSaving(true)
    try {
      await createCashMovement(cashSessionId, { tipo, monto: monto.trim(), motivo: motivo.trim() })
      onCreated()
      onClose()
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'No se pudo registrar el movimiento. Intenta nuevamente.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Agregar movimiento"
      footer={
        <>
          <Button type="button" variant="secondary" onClick={handleClose} disabled={saving}>
            Cancelar
          </Button>
          <Button type="submit" form="movement-modal-form" isLoading={saving}>
            Registrar
          </Button>
        </>
      }
    >
      <form id="movement-modal-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
        <Select
          label="Tipo"
          value={tipo}
          onChange={(event) => setTipo(event.target.value as typeof tipo)}
          disabled={saving}
          options={[
            { value: 'ingreso', label: 'Ingreso' },
            { value: 'egreso', label: 'Egreso' },
            { value: 'retiro', label: 'Retiro' },
          ]}
        />
        <Input
          label="Monto"
          type="number"
          min="0.01"
          step="0.01"
          value={monto}
          onChange={(event) => setMonto(event.target.value)}
          error={montoError}
          disabled={saving}
          required
        />
        <Input
          label="Motivo"
          value={motivo}
          onChange={(event) => setMotivo(event.target.value)}
          error={motivoError}
          disabled={saving}
          required
        />
        {formError && (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        )}
      </form>
    </Modal>
  )
}

function CloseTurnoModal({
  open,
  cashSessionId,
  onClose,
  onClosed,
}: {
  open: boolean
  cashSessionId: string
  onClose: () => void
  onClosed: () => void
}) {
  const [efectivoContado, setEfectivoContado] = useState('')
  const [montoError, setMontoError] = useState<string | undefined>(undefined)
  const [formError, setFormError] = useState<string | null>(null)
  const [closing, setClosing] = useState(false)
  const [result, setResult] = useState<CashSessionResponse | null>(null)

  useEffect(() => {
    if (!open) return
    setEfectivoContado('')
    setMontoError(undefined)
    setFormError(null)
    setResult(null)
  }, [open])

  if (!open) return null

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const num = Number(efectivoContado)
    if (!efectivoContado.trim() || !Number.isFinite(num) || num < 0) {
      setMontoError('El efectivo contado debe ser 0 o mayor')
      return
    }
    setMontoError(undefined)

    setClosing(true)
    try {
      const closed = await closeCashSession(cashSessionId, { efectivo_contado: efectivoContado.trim() })
      setResult(closed)
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'No se pudo cerrar el turno. Intenta nuevamente.')
    } finally {
      setClosing(false)
    }
  }

  if (result) {
    // `diferencia` (backend, §D): efectivo_contado - efectivo_esperado.
    const diferencia = Number(result.diferencia ?? '0')
    return (
      <Modal open={open} onClose={onClosed} title="Turno cerrado" footer={<Button type="button" onClick={onClosed}>Listo</Button>}>
        <div className="flex flex-col gap-2 text-sm">
          <SummaryRow label="Efectivo esperado" value={`$${result.efectivo_esperado ?? '0.00'}`} />
          <SummaryRow label="Efectivo contado" value={`$${result.efectivo_contado ?? '0.00'}`} />
          <SummaryRow label="Diferencia" value={`$${result.diferencia ?? '0.00'}`} emphasis />
          {diferencia !== 0 && (
            <p className={`text-xs ${diferencia > 0 ? 'text-success-700' : 'text-danger-700'}`}>
              {diferencia > 0 ? 'Sobrante' : 'Faltante'} respecto de lo esperado por el sistema.
            </p>
          )}
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      onClose={() => !closing && onClose()}
      title="Cerrar turno"
      footer={
        <>
          <Button type="button" variant="secondary" onClick={onClose} disabled={closing}>
            Cancelar
          </Button>
          <Button type="submit" form="close-turno-form" isLoading={closing}>
            Cerrar turno
          </Button>
        </>
      }
    >
      <form id="close-turno-form" onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
        <p className="text-sm text-gray-600">
          Revisá el desglose de pagos y movimientos de este turno antes de confirmar. El efectivo esperado y la
          diferencia los calcula el sistema — se muestran recién después de cerrar.
        </p>
        <Input
          label="Efectivo contado"
          type="number"
          min="0"
          step="0.01"
          value={efectivoContado}
          onChange={(event) => setEfectivoContado(event.target.value)}
          error={montoError}
          disabled={closing}
          required
        />
        {formError && (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        )}
      </form>
    </Modal>
  )
}
