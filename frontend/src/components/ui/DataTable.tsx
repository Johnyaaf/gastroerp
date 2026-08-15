import type { ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { totalPages as computeTotalPages } from '@/lib/pagination'
import { Button } from './Button'

export interface Column<T> {
  key: string
  header: string
  render: (row: T) => ReactNode
  className?: string
}

export interface DataTablePagination {
  /** 1-indexada. */
  page: number
  pageSize: number
  totalItems: number
  onPageChange: (page: number) => void
}

interface DataTableProps<T> {
  columns: Column<T>[]
  /** Filas de la página ACTUAL únicamente — este componente nunca pagina en cliente. */
  rows: T[]
  getRowKey: (row: T) => string
  emptyMessage?: string
  /** Si se omite, la tabla se renderiza sin pie de paginación (listas cortas que no la necesitan). */
  pagination?: DataTablePagination
}

/**
 * Tabla con paginación server-side real: el padre es dueño del estado de
 * página y de la carga de datos (vía `toLimitOffset` de `@/lib/pagination`);
 * este componente solo pide cambios de página y muestra lo que se le pasa.
 * En `md-` (teléfono) se colapsa a una lista de tarjetas — ambas
 * representaciones existen en el DOM, alternadas por clases responsive de
 * Tailwind (`hidden md:block` / `md:hidden`), sin JS de media queries.
 */
export function DataTable<T>({
  columns,
  rows,
  getRowKey,
  emptyMessage = 'Sin datos',
  pagination,
}: DataTableProps<T>) {
  if (rows.length === 0) {
    return <p className="px-4 py-8 text-center text-sm text-gray-500">{emptyMessage}</p>
  }

  return (
    <div>
      {/* Desktop / tablet: tabla real */}
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={`px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-gray-500 ${column.className ?? ''}`}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 bg-white">
            {rows.map((row) => (
              <tr key={getRowKey(row)} className="hover:bg-gray-50">
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={`px-4 py-2.5 text-sm text-gray-700 ${column.className ?? ''}`}
                  >
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Teléfono: lista de tarjetas apiladas, un campo por línea (§4) */}
      <ul className="flex flex-col gap-3 md:hidden">
        {rows.map((row) => (
          <li key={getRowKey(row)} className="rounded-lg border border-gray-200 bg-white p-3 shadow-sm">
            <dl className="flex flex-col gap-1.5">
              {columns.map((column) => (
                <div key={column.key} className="flex items-center justify-between gap-3 text-sm">
                  <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">
                    {column.header}
                  </dt>
                  <dd className="text-right text-gray-900">{column.render(row)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>

      {pagination && <DataTablePaginationFooter {...pagination} />}
    </div>
  )
}

function DataTablePaginationFooter({ page, pageSize, totalItems, onPageChange }: DataTablePagination) {
  const lastPage = computeTotalPages(totalItems, pageSize)
  const rangeStart = totalItems === 0 ? 0 : (page - 1) * pageSize + 1
  const rangeEnd = Math.min(page * pageSize, totalItems)

  return (
    <div className="mt-3 flex items-center justify-between gap-4 border-t border-gray-200 pt-3">
      <p className="text-sm text-gray-500">
        Mostrando <span className="font-medium text-gray-700">{rangeStart}</span>–
        <span className="font-medium text-gray-700">{rangeEnd}</span> de{' '}
        <span className="font-medium text-gray-700">{totalItems}</span>
      </p>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          aria-label="Página anterior"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        </Button>
        <span className="text-sm text-gray-600">
          Página {page} de {lastPage}
        </span>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= lastPage}
          aria-label="Página siguiente"
        >
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
    </div>
  )
}
