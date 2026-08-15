import type { ReactNode } from 'react'

type Tone = 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'brand'

const toneClasses: Record<Tone, string> = {
  success: 'bg-success-50 text-success-700 ring-success-600/20',
  warning: 'bg-warning-50 text-warning-700 ring-warning-600/20',
  danger: 'bg-danger-50 text-danger-700 ring-danger-600/20',
  info: 'bg-info-50 text-info-700 ring-info-600/20',
  neutral: 'bg-gray-100 text-gray-700 ring-gray-500/20',
  brand: 'bg-brand-50 text-brand-700 ring-brand-600/20',
}

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${toneClasses[tone]}`}
    >
      {children}
    </span>
  )
}

type StatusKind = 'activo' | 'disponible'

const STATUS_LABELS: Record<StatusKind, [truthy: string, falsy: string]> = {
  activo: ['Activo', 'Inactivo'],
  disponible: ['Disponible', 'No disponible'],
}

// activo/inactivo: verde/gris (05_FRONTEND_MODULE_01_SPEC.md §5).
// disponible/no disponible: verde/ámbar — semántica distinta a propósito
// (no disponible es un estado operativo temporal, no un catálogo apagado).
const STATUS_TONES: Record<StatusKind, [truthy: Tone, falsy: Tone]> = {
  activo: ['success', 'neutral'],
  disponible: ['success', 'warning'],
}

/**
 * Badge de conveniencia para los pares de estado booleano que comparten casi
 * todas las entidades del Módulo 01: `activo`/`inactivo` (catálogo) y
 * `disponible`/`no disponible` (operativo). Un mismo significado usa
 * siempre el mismo color en toda la app (§5).
 */
export function StatusBadge({ kind = 'activo', value }: { kind?: StatusKind; value: boolean }) {
  const [truthyLabel, falsyLabel] = STATUS_LABELS[kind]
  const [truthyTone, falsyTone] = STATUS_TONES[kind]
  return <Badge tone={value ? truthyTone : falsyTone}>{value ? truthyLabel : falsyLabel}</Badge>
}
