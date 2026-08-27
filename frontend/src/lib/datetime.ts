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
