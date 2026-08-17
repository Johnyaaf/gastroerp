import { useEffect, useRef } from 'react'

/**
 * Polling reutilizable (07_FRONTEND_MODULE_02_SPEC.md §E.1/§E.2/§L: 5-8s en
 * Mesas, 3-4s en Orden/Cocina) — `delayMs: null` desactiva el polling sin
 * desmontar el componente. `callback` se lee vía `useRef` (mismo patrón ya
 * usado en `Modal`/`Drawer` para `onClose`) para que un cambio de identidad
 * del callback en cada render no reinicie el intervalo.
 */
export function useInterval(callback: () => void, delayMs: number | null): void {
  const callbackRef = useRef(callback)

  useEffect(() => {
    callbackRef.current = callback
  }, [callback])

  useEffect(() => {
    if (delayMs === null) return
    const id = window.setInterval(() => callbackRef.current(), delayMs)
    return () => window.clearInterval(id)
  }, [delayMs])
}
