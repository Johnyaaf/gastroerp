import { useEffect, useState } from 'react'
import { useAuth } from '@/auth/AuthContext'
import { getUser } from '@/api/resources'

/**
 * Resuelve `usuario_id` → nombre, best-effort (09_FRONTEND_MODULE_03_SPEC.md
 * §7.5/§7.7, Bloque 3: los listados de movimientos/turnos piden mostrar
 * "usuario", pero `GET /users/{id}` exige `users.view` — permiso que
 * CAJERO/GARZÓN no tienen (08_MODULE_03_CAJA_SPEC.md §G). El propio usuario
 * autenticado siempre se resuelve sin red (ya se conoce su nombre); para
 * cualquier otro id, sin `users.view` no se intenta el fetch (evita un 403
 * garantizado) y se muestra un id corto en su lugar — degradado, no roto.
 */
export function useUsuarioNames(ids: string[]): (id: string) => string {
  const { me, hasPermission } = useAuth()
  const canResolve = hasPermission('users.view')
  const [names, setNames] = useState<Map<string, string>>(new Map())
  const idsKey = Array.from(new Set(ids)).sort().join(',')

  useEffect(() => {
    if (!canResolve || !idsKey) return
    const pending = idsKey.split(',').filter((id) => id !== me?.user.id)
    if (pending.length === 0) return

    let cancelled = false
    void Promise.all(
      pending.map(async (id) => {
        try {
          const user = await getUser(id)
          return [id, user.nombre] as const
        } catch {
          return [id, null] as const
        }
      }),
    ).then((results) => {
      if (cancelled) return
      setNames((prev) => {
        const next = new Map(prev)
        for (const [id, nombre] of results) {
          if (nombre) next.set(id, nombre)
        }
        return next
      })
    })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsKey, canResolve])

  return (id: string) => {
    if (me && id === me.user.id) return me.user.nombre
    return names.get(id) ?? `Usuario ${id.slice(0, 8)}`
  }
}
