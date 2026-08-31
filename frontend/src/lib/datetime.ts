/**
 * Fecha/hora legible en español (09_FRONTEND_MODULE_03_SPEC.md §7.5/§7.7,
 * Bloque 3): primera vez que el frontend muestra un timestamp crudo del
 * backend en pantalla (antes solo se usaban para ordenar/pollear, nunca se
 * mostraban).
 */
const formatter = new Intl.DateTimeFormat('es-CL', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export function formatDateTime(iso: string): string {
  return formatter.format(new Date(iso))
}

const dateFormatter = new Intl.DateTimeFormat('es-CL', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
})

/**
 * Para campos `date` puros del backend (ej. `purchase_orders.fecha`, sin
 * componente de hora) — a diferencia de `formatDateTime`, construye la
 * fecha con año/mes/día locales en vez de `new Date(isoDate)`: ese
 * constructor interpreta "YYYY-MM-DD" como medianoche UTC, que en un huso
 * horario con offset negativo (ej. America/Santiago) se muestra como el
 * día anterior — un corrimiento de un día real, no cosmético (Módulo 05
 * frontend Bloque 2).
 */
export function formatDate(isoDate: string): string {
  const parts = isoDate.split('-')
  const year = Number(parts[0])
  const month = Number(parts[1])
  const day = Number(parts[2])
  return dateFormatter.format(new Date(year, month - 1, day))
}
