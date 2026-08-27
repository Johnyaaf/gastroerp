import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useActiveLocation } from '@/location/LocationContext'
import { listCashSessions } from '@/api/resources'
import type { CashSessionResponse } from '@/api/types'

export interface CashSessionState {
  loading: boolean
  error: 'failed' | null
  /**
   * Turno abierto en el local activo — cualquiera, no necesariamente el que
   * abrió el usuario actual (09_FRONTEND_MODULE_03_SPEC.md §6: el gate de
   * acceso al POS es "¿hay un turno abierto en el local?", no "¿lo abrí
   * yo?" — así un GARZÓN sin `cash_sessions.open` ve el turno que ya abrió
   * el CAJERO, en vez de quedar bloqueado). `null` si no hay ninguno.
   *
   * Un local puede tener más de una caja con turno abierto simultáneamente
   * (08_MODULE_03_CAJA_SPEC.md §D lo permite explícitamente, ej. barra +
   * salón) — este contexto toma el primero que devuelve el backend. Límite
   * conocido de este Bloque, documentado en el informe de entrega: no
   * distingue "cuál" turno, solo "si hay alguno".
   */
  openSession: CashSessionResponse | null
  reload: () => void
}

const CashSessionContext = createContext<CashSessionState | null>(null)

export function CashSessionProvider({ children }: { children: ReactNode }) {
  const { selectedLocationId } = useActiveLocation()
  const [reloadToken, setReloadToken] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<'failed' | null>(null)
  const [openSession, setOpenSession] = useState<CashSessionResponse | null>(null)

  useEffect(() => {
    if (!selectedLocationId) {
      setOpenSession(null)
      setLoading(false)
      setError(null)
      return
    }

    let cancelled = false
    setLoading(true)
    setError(null)

    listCashSessions({ location_id: selectedLocationId, estado: 'abierta', limit: 1 })
      .then((page) => {
        if (cancelled) return
        setOpenSession(page.items[0] ?? null)
      })
      .catch(() => {
        if (!cancelled) setError('failed')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [selectedLocationId, reloadToken])

  const value = useMemo<CashSessionState>(
    () => ({ loading, error, openSession, reload: () => setReloadToken((t) => t + 1) }),
    [loading, error, openSession],
  )

  return <CashSessionContext.Provider value={value}>{children}</CashSessionContext.Provider>
}

export function useCashSession(): CashSessionState {
  const ctx = useContext(CashSessionContext)
  if (!ctx) throw new Error('useCashSession debe usarse dentro de <CashSessionProvider>')
  return ctx
}

/**
 * Única fuente de verdad de "¿el POS está desbloqueado?" — la misma
 * condición que decide si `PosSessionGate` deja pasar `children` decide
 * también si el header de `PosLayout` muestra los links "Mesas"/"Cocina"
 * (si no, quedan visibles y clickeables sin llevar a ningún lado detrás
 * del gate — confusión gratuita). Un solo lugar, para que ambos usos no
 * puedan desincronizarse.
 */
export function isPosUnlocked(cashSession: CashSessionState, selectedLocationId: string | null): boolean {
  if (!selectedLocationId) return true
  return !cashSession.loading && !cashSession.error && cashSession.openSession !== null
}
