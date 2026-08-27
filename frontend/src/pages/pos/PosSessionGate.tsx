import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'
import { useActiveLocation } from '@/location/LocationContext'
import { isPosUnlocked, useCashSession } from './CashSessionContext'
import { ApiError } from '@/api/client'
import { listCashRegisters, openCashSession } from '@/api/resources'
import { useApiResource } from '@/hooks/useApiResource'
import { useToast } from '@/components/ui/Toast'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { PageHeader } from '@/components/layout/PageHeader'
import { LoadingState, EmptyState, ErrorState } from '@/components/ui/States'

/**
 * Gate de turno de caja (09_FRONTEND_MODULE_03_SPEC.md §6, §7.1, Bloque 1):
 * mientras no haya un turno abierto en el local activo, el resto del modo
 * POS (Mesas, Orden, Cocina) queda bloqueado detrás de esta pantalla — se
 * monta envolviendo el `<Outlet/>` en `PosLayout`, así que ninguna ruta
 * anidada llega a renderizar hasta que el gate lo permite.
 *
 * Sin local seleccionado no bloquea nada — deja pasar para que
 * `MesasPosPage` muestre su propio `EmptyState` de "sin local asignado"
 * (criterio ya establecido en ese componente, no se duplica acá).
 */
export function PosSessionGate({ children }: { children: ReactNode }) {
  const { selectedLocationId } = useActiveLocation()
  const { hasPermission } = useAuth()
  const cashSession = useCashSession()

  if (isPosUnlocked(cashSession, selectedLocationId)) return <>{children}</>

  // Inalcanzable en la práctica: `isPosUnlocked` ya devolvió `true` arriba
  // si `selectedLocationId` fuera null. Solo acá para que TS angoste el
  // tipo a `string` en `AperturaTurnoForm` de abajo.
  if (!selectedLocationId) return null

  if (cashSession.loading) return <LoadingState label="Verificando turno de caja…" />

  if (cashSession.error) {
    return (
      <ErrorState
        description="No se pudo verificar el turno de caja de este local."
        action={
          <Button variant="secondary" onClick={cashSession.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  if (hasPermission('cash_sessions.open')) {
    return <AperturaTurnoForm locationId={selectedLocationId} onOpened={cashSession.reload} />
  }

  // Caso GARZÓN (§6): cash_sessions.view sin .open, y todavía no hay ningún
  // turno abierto en el local — mensaje de espera, nunca un formulario que
  // no puede usar.
  return (
    <EmptyState
      title="Todavía no hay un turno de caja abierto"
      description="Esperá a que un cajero abra el turno para poder operar el POS."
    />
  )
}

function AperturaTurnoForm({ locationId, onOpened }: { locationId: string; onOpened: () => void }) {
  const { hasPermission } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const canManageCashRegisters = hasPermission('cash_registers.manage')

  const registersResource = useApiResource(
    () => listCashRegisters({ location_id: locationId, limit: 200 }),
    true,
    [locationId],
  )
  const registers = useMemo(
    () => (registersResource.data?.items ?? []).filter((r) => r.activo),
    [registersResource.data],
  )

  const [cashRegisterId, setCashRegisterId] = useState('')
  const [fondoInicial, setFondoInicial] = useState('0')
  const [fondoError, setFondoError] = useState<string | undefined>(undefined)
  const [formError, setFormError] = useState<string | null>(null)
  const [opening, setOpening] = useState(false)

  useEffect(() => {
    if (!cashRegisterId && registers.length > 0) setCashRegisterId(registers[0]!.id)
  }, [registers, cashRegisterId])

  if (registersResource.loading) return <LoadingState label="Cargando cajas…" />

  if (registersResource.error) {
    return (
      <ErrorState
        description="No se pudieron cargar las cajas de este local."
        action={
          <Button variant="secondary" onClick={registersResource.reload}>
            Reintentar
          </Button>
        }
      />
    )
  }

  if (registers.length === 0) {
    return (
      <EmptyState
        title="No existen cajas configuradas"
        description="Configurá al menos una caja para este local antes de abrir un turno."
        action={
          canManageCashRegisters ? (
            <Button type="button" onClick={() => navigate('/cajas')}>
              Crear caja
            </Button>
          ) : undefined
        }
      />
    )
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const fondo = Number(fondoInicial)
    if (!fondoInicial.trim() || !Number.isFinite(fondo) || fondo < 0) {
      setFondoError('El fondo inicial debe ser 0 o mayor')
      return
    }
    setFondoError(undefined)

    if (!cashRegisterId) {
      setFormError('Selecciona una caja.')
      return
    }

    setOpening(true)
    try {
      await openCashSession({ cash_register_id: cashRegisterId, fondo_inicial: fondoInicial.trim() })
      toast.success('Turno abierto correctamente.')
      onOpened()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // §6: otro dispositivo abrió el turno de esta caja mientras
        // completábamos el formulario — mostramos el detail real del
        // backend y refrescamos (si el turno recién abierto es de este
        // mismo local, el gate lo detecta y desbloquea el POS solo).
        toast.error(err.message || 'Ya hay un turno abierto en esta caja.')
        onOpened()
      } else if (err instanceof ApiError) {
        setFormError(err.message || 'No se pudo abrir el turno. Intenta nuevamente.')
      } else {
        setFormError('No se pudo conectar con el servidor. Intenta nuevamente.')
      }
    } finally {
      setOpening(false)
    }
  }

  return (
    <div className="mx-auto flex max-w-md flex-col gap-6">
      <PageHeader
        title="Abrir turno de caja"
        description="Seleccioná una caja e ingresá el fondo inicial para empezar a operar."
      />
      <form
        onSubmit={handleSubmit}
        noValidate
        className="flex flex-col gap-4 rounded-lg border border-gray-200 bg-white p-4 shadow-sm"
      >
        <Select
          label="Caja"
          value={cashRegisterId}
          onChange={(event) => setCashRegisterId(event.target.value)}
          disabled={opening}
          options={registers.map((r) => ({ value: r.id, label: r.nombre }))}
        />
        <Input
          label="Fondo inicial"
          type="number"
          min="0"
          step="0.01"
          value={fondoInicial}
          onChange={(event) => setFondoInicial(event.target.value)}
          error={fondoError}
          disabled={opening}
          required
        />
        {formError && (
          <p role="alert" className="text-sm text-red-600">
            {formError}
          </p>
        )}
        <Button type="submit" isLoading={opening}>
          Abrir turno
        </Button>
      </form>
    </div>
  )
}
