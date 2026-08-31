import type { ReactNode } from 'react'
import { CheckCircle2 } from 'lucide-react'
import type { OrderItemState, OrderServiceState } from '@/lib/orderStates'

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

// order_items.estado / orders.estado_servicio (Módulo 02): dominio de
// valores distinto al booleano de arriba, StatusBadge no aplica —
// extensión colocada en el mismo módulo (07_FRONTEND_MODULE_02_SPEC.md §F).

const ORDER_ITEM_STATE_LABELS: Record<OrderItemState, string> = {
  nuevo: 'Nuevo',
  recibido: 'Recibido',
  en_preparacion: 'En preparación',
  listo: 'Listo',
  entregado: 'Entregado',
  cancelado: 'Cancelado',
}

const ORDER_ITEM_STATE_TONES: Record<OrderItemState, Tone> = {
  nuevo: 'neutral',
  recibido: 'info',
  en_preparacion: 'warning',
  listo: 'success',
  entregado: 'success',
  cancelado: 'danger',
}

/** `order_items.estado`: nuevo (gris) → recibido (azul) → en_preparacion
 * (ámbar) → listo (verde) → entregado (verde + check) — o cancelado (rojo,
 * tachado) desde cualquiera de los anteriores. */
export function OrderItemStatusBadge({ estado }: { estado: OrderItemState }) {
  return (
    <Badge tone={ORDER_ITEM_STATE_TONES[estado]}>
      {estado === 'entregado' && <CheckCircle2 className="h-3 w-3" aria-hidden="true" />}
      <span className={estado === 'cancelado' ? 'line-through' : undefined}>
        {ORDER_ITEM_STATE_LABELS[estado]}
      </span>
    </Badge>
  )
}

const ORDER_SERVICE_STATE_LABELS: Record<OrderServiceState, string> = {
  abierta: 'Abierta',
  en_preparacion: 'En preparación',
  servida: 'Servida',
  cerrada: 'Cerrada',
  anulada: 'Anulada',
}

const ORDER_SERVICE_STATE_TONES: Record<OrderServiceState, Tone> = {
  abierta: 'info',
  en_preparacion: 'warning',
  servida: 'success',
  cerrada: 'neutral',
  anulada: 'danger',
}

/** `orders.estado_servicio` — valor desconocido (no en el enum real) se
 * muestra crudo en gris en vez de romper la pantalla, no debería ocurrir
 * nunca en la práctica. */
export function OrderServiceStatusBadge({ estado }: { estado: OrderServiceState | string }) {
  const isKnown = (ORDER_SERVICE_STATE_LABELS as Record<string, string>)[estado] !== undefined
  if (!isKnown) return <Badge tone="neutral">{estado}</Badge>
  const known = estado as OrderServiceState
  return <Badge tone={ORDER_SERVICE_STATE_TONES[known]}>{ORDER_SERVICE_STATE_LABELS[known]}</Badge>
}

// cash_sessions.estado (Módulo 03, Bloque 3): "abierta"/"cerrada" — mismo
// criterio que OrderServiceStatusBadge (extensión mencionada en
// 09_FRONTEND_MODULE_03_SPEC.md §5, "StatusBadge extendido para
// cash_sessions.estado").

const CASH_SESSION_STATE_LABELS: Record<string, string> = {
  abierta: 'Abierta',
  cerrada: 'Cerrada',
}

const CASH_SESSION_STATE_TONES: Record<string, Tone> = {
  abierta: 'info',
  cerrada: 'neutral',
}

export function CashSessionStatusBadge({ estado }: { estado: string }) {
  const label = CASH_SESSION_STATE_LABELS[estado]
  if (!label) return <Badge tone="neutral">{estado}</Badge>
  return <Badge tone={CASH_SESSION_STATE_TONES[estado] ?? 'neutral'}>{label}</Badge>
}

// recipes: vigente (verde) vs. histórica (gris, de solo lectura — nunca se
// edita una versión cerrada) — 10_MODULE_04_SPEC.md §F, 11_FRONTEND_MODULE_04_SPEC.md
// §F, Bloque 1.
export function RecipeStatusBadge({ vigente }: { vigente: boolean }) {
  return <Badge tone={vigente ? 'success' : 'neutral'}>{vigente ? 'Vigente' : 'Histórica'}</Badge>
}

// purchase_orders.estado (Módulo 05, 12_MODULE_05_SPEC.md §D — 5 valores
// exactos, sin agregar ninguno más; 13_FRONTEND_MODULE_05_SPEC.md §F.2,
// §G, Bloque 2): borrador gris, enviada azul, recibida_parcial ámbar,
// recibida_completa verde, cancelada rojo + tachado — mismo criterio de
// tachado ya usado en OrderItemStatusBadge para "cancelado".
const PURCHASE_ORDER_STATE_LABELS: Record<string, string> = {
  borrador: 'Borrador',
  enviada: 'Enviada',
  recibida_parcial: 'Recibida parcial',
  recibida_completa: 'Recibida completa',
  cancelada: 'Cancelada',
}

const PURCHASE_ORDER_STATE_TONES: Record<string, Tone> = {
  borrador: 'neutral',
  enviada: 'info',
  recibida_parcial: 'warning',
  recibida_completa: 'success',
  cancelada: 'danger',
}

/** Valor desconocido (no en el enum real) se muestra crudo en gris en vez
 * de romper la pantalla — no debería ocurrir nunca en la práctica, mismo
 * criterio que `OrderServiceStatusBadge`. */
export function PurchaseOrderStatusBadge({ estado }: { estado: string }) {
  const label = PURCHASE_ORDER_STATE_LABELS[estado]
  if (!label) return <Badge tone="neutral">{estado}</Badge>
  return (
    <Badge tone={PURCHASE_ORDER_STATE_TONES[estado] ?? 'neutral'}>
      <span className={estado === 'cancelada' ? 'line-through' : undefined}>{label}</span>
    </Badge>
  )
}
