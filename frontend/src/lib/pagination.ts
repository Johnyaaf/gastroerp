/**
 * Traduce el estado de paginación de `DataTable` (página 1-indexada +
 * tamaño de página) a los parámetros `limit`/`offset` que consumirá una
 * request real al backend (05_FRONTEND_MODULE_01_SPEC.md §10: "Paginación
 * limit/offset en todo listado — decisión de arquitectura, no opcional").
 *
 * Vive separado de DataTable a propósito: DataTable es presentacional (no
 * sabe cómo se obtienen los datos), esto es lo que un hook de fetching
 * usaría para armar la query string real.
 */
export interface LimitOffset {
  limit: number
  offset: number
}

export function toLimitOffset(page: number, pageSize: number): LimitOffset {
  const safePage = Math.max(1, page)
  return { limit: pageSize, offset: (safePage - 1) * pageSize }
}

export function totalPages(totalItems: number, pageSize: number): number {
  if (pageSize <= 0) return 1
  return Math.max(1, Math.ceil(totalItems / pageSize))
}
