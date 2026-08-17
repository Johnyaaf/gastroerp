# GastroERP — Auditoría del Módulo 03: Caja / Cobros / Cierre

**Versión:** 0.1 — Auditoría pre-especificación. NO es Code-Ready.
**Estado:** Para tu revisión. No autoriza desarrollo.
**Método:** auditado contra el estado real confirmado en `06_MODULE_02_SPEC.md`
v1.5, `07_FRONTEND_MODULE_02_SPEC.md` v1.1, y los informes de entrega reales
de Codex — no contra el diseño especulativo de Fase 0 de `03_DATABASE.md
§6`, que se escribió antes de que existiera código y nunca se auditó hasta
ahora.

---

## 1. Estado real del backend

| Entidad | Estado real |
|---|---|
| `orders` | Real, completo (Módulo 02). `estado_servicio` incluye `cerrada` en el enum, **pero ningún caso de uso del sistema la produce nunca** — reservada explícitamente para este módulo. |
| `order_items` | Real, completo. |
| `payment_methods` | Real (Módulo 01). Company-scoped, **sin `location_id`** (confirmado explícitamente durante el Módulo 02 — no es una omisión, es diseño). |
| `pos_terminals` | Real (Módulo 01). Location-scoped, con aislamiento por local ya corregido (deuda técnica cerrada durante el Módulo 02). **Campos reales no verificados en esta auditoría** — ver §6. |
| `payments`, `payment_reconciliations`, `cash_registers`, `cash_sessions`, `cash_movements` | **No existen. Cero implementación.** Todo lo que dice `03_DATABASE.md §6` sobre estas cinco tablas es diseño de Fase 0, nunca contrastado con una sola línea de código real. Se audita como propuesta a validar, no como hecho. |
| `orders.total` | Real, se calcula y mantiene correctamente (Módulo 02). |
| `orders.descuento_total` / `orders.propina_total` | **Existen en el schema, pero ningún endpoint de los 3 incrementos del Módulo 02 los escribe nunca** — confirmado explícitamente en el resumen consolidado del Módulo 02. Siempre quedan en `0`. Esto no es deuda de Módulo 02 (la decisión L dijo dónde viven esos campos, no quién los escribe) — es, casi con certeza, responsabilidad de este módulo. |
| `users` / `roles` / `permissions` | Real. 31 permisos totales (24 Módulo 01 + 7 Módulo 02). **Cero permisos de Caja existen todavía.** |
| `locations` / `tables` | Real. `tables.estado` incluye `en_pago`, **nunca usado** — `06_MODULE_02_SPEC.md §D` lo reserva explícitamente: *"en_pago queda reservado para cuando el futuro Módulo de Caja empiece a procesar el cobro"*. |
| `audit_logs` | Real, patrón establecido (acciones sensibles con motivo). |
| `cancellation_reasons` | Real (Módulo 01), reutilizado por Módulo 02 para cancelaciones — no aplica directamente a Caja salvo que decidas que un pago anulado también use este catálogo (§11). |

---

## 2. Componentes de frontend reutilizables (confirmado, no rediseño)

Todo lo que ya existe se reutiliza sin cambios: `AuthContext`,
`LocationContext`, `PermissionGuard`/`hasAnyPermission`, cliente API con
interceptor de refresh, `Toast`, `ConfirmDialog`, `Modal`/`Drawer`,
`StatusBadge` (necesita extensión de dominio de valores, mismo patrón que
ya se hizo para estados de `order_items`), `DataTable`/paginación,
`CatalogContext` del modo POS (para mostrar qué se está cobrando con
nombres resueltos, no ids crudos). El modo POS (`PosLayout`) es candidato
natural para alojar Caja como una pantalla más de ese mismo modo — no un
tercer layout separado, a menos que la auditoría de UX (que todavía no
corresponde hacer, §10 de tu prompt) diga lo contrario.

---

## 3. Entidades existentes con impacto directo en Caja — detalle

- `orders.estado_servicio = servida`: única entrada válida a Caja. Una
  orden `abierta`/`en_preparacion` no debería poder cobrarse (ítems sin
  entregar todavía) — **decisión a confirmar, no asumida** (§11).
- `orders.total`: el monto de referencia contra el que se cobra. Ya es
  confiable (se recalcula transaccionalmente).
- `orders.anulada`: una orden anulada nunca debería llegar a Caja — no
  hay ambigüedad real aquí, es consecuencia directa de que `anulada` es
  terminal y `servida`/`anulada` son mutuamente excluyentes.
- `tables.estado = en_pago`: el campo existe, nadie lo escribe. Este
  módulo es, con alta probabilidad, quien debe empezar a usarlo — pero
  **el momento exacto de la transición (¿al abrir el cobro, o solo al
  cerrarlo?) es una decisión de negocio, no la asumo** (§11).

---

## 4. Endpoints existentes relevantes

Ninguno de Caja — no existen. Los únicos endpoints relevantes como
**dependencia** (no como algo que este módulo construye) son los ya
confirmados de `07_FRONTEND_MODULE_02_SPEC.md §H`: `GET /orders/{id}`
(para traer la orden a cobrar, con sus ítems), `GET /orders?estado=servida`
(para listar órdenes pendientes de cobro — mismo patrón de filtro ya
usado en la Vista de Cocina).

---

## 5. Qué falta (backend, sin ambigüedad)

- Endpoint(s) para registrar un pago contra una orden.
- Endpoint para cerrar la orden (`servida → cerrada`), sea el mismo paso
  que registrar el pago o uno separado — **decisión de diseño real, §11**.
- Endpoint(s) de apertura/cierre de turno de caja, si se decide que es
  parte del MVP (§9).
- Endpoint para registrar movimientos manuales de caja (si aplica al MVP).
- Endpoint para escribir `orders.descuento_total`/`propina_total` — hoy
  no existe ninguna vía, en ningún módulo.
- Permisos nuevos (propuesta a validar, no cerrada): algo como
  `orders.collect_payment`, `orders.close`, `cash_sessions.open`,
  `cash_sessions.close`, `cash_sessions.manage_movements`,
  `payments.view`. **No los doy por definitivos** — el catálogo final se
  cierra recién en la especificación Code-Ready, después de tus
  decisiones.

---

## 6. Gaps y contradicciones reales

**G1 — Verificación pendiente, no crítica hasta confirmar: campos reales
de `pos_terminals`.** El diseño de Fase 0 proponía `nombre, proveedor,
codigo_comercio`. Nunca confirmé esto contra el código real durante el
Módulo 02 (no hizo falta entonces). Antes de diseñar cómo un pago se
vincula a una terminal, hay que confirmar los campos reales — va en la
lista de verificación de Codex (§11, junto con las demás).

**G2 — El más serio, encontrado al revisar deuda técnica pendiente.**
`03_DATABASE.md §10.7` dice, textual, desde el cierre del Módulo 01:
*"Bloqueante antes de construir el módulo POS/Ventas: o bien (a) se
cambia el endpoint de DELETE a un patrón de desactivación... o (b) se
agrega una validación explícita que impida el DELETE físico en cuanto
exista al menos un order_item referenciando esa variante."* **El Módulo
02 (que es exactamente "POS/Ventas") se construyó sin que esto se
resolviera.** Hoy existen `order_items` reales que referencian
`product_variant_id`, y el DELETE físico de variantes sigue sin ninguna
protección confirmada.

Hay dos escenarios posibles, y no sé cuál es real sin verificarlo:
- **(a)** La FK de `order_items.product_variant_id → product_variants.id`
  tiene el comportamiento por defecto de PostgreSQL (`ON DELETE
  RESTRICT`) — en ese caso, intentar borrar una variante con historial de
  ventas ya falla a nivel de base de datos. El riesgo real sería solo de
  UX (un error 500 feo en vez de un mensaje claro), no de integridad de
  datos.
- **(b)** La FK no tiene esa protección (¿`ON DELETE CASCADE` o
  `SET NULL`?) — en ese caso, el riesgo es real y activo: hoy mismo se
  podría borrar una variante y perder o corromper silenciosamente el
  detalle histórico de una venta ya cerrada... o, peor, a punto de
  cerrarse por este módulo.

**No lo doy por resuelto de ninguna manera — es la primera pregunta de
la lista de verificación de §11**, porque Caja es exactamente el módulo
que convierte una venta en un registro financiero permanente: si vamos a
construir cobros reales sobre datos que podrían no tener la integridad
histórica garantizada, hay que saberlo antes, no después.

**G3 — `orders.descuento_total`/`propina_total` sin dueño.** Ya
detallado en §1 — nadie los escribe hoy. Este módulo es el candidato
natural, pero no asumo que la decisión L del Módulo 02 ("ambos a nivel de
orden") incluya implícitamente "y Caja los setea" — lo marco como
decisión (§11).

---

## 7. Riesgos de concurrencia — escenarios a testear

Mismo principio ya establecido (`02_ARCHITECTURE.md §5.2`, bloqueo
transaccional sobre agregados compartidos), aplicado a los casos nuevos
de este módulo:

- **Doble cobro de la misma orden** desde dos dispositivos (dos cajeros,
  o el mismo cajero con dos pestañas): debe resolverse igual que la
  apertura de mesa — `UPDATE ... WHERE estado_servicio = 'servida'`
  condicional al registrar el pago que cierra la orden, 409 explícito
  para el segundo.
- **Pago parcial concurrente con otro pago parcial** (si el MVP permite
  pagos múltiples, §11): `SELECT ... FOR UPDATE` sobre la orden al sumar
  pagos contra el total, mismo patrón ya usado para `orders.total` en
  Módulo 02.
- **Cobrar una orden que en paralelo alguien está anulando** (poco
  probable pero posible — un GERENTE anula mientras un CAJERO está
  cobrando): debe fallar uno de los dos con 409, nunca terminar con una
  orden anulada y cobrada a la vez.
- **Apertura de turno de caja simultánea** en la misma `cash_register`
  desde dos dispositivos (si el MVP incluye turnos, §11): mismo patrón
  condicional que apertura de mesa.

---

## 8. Dependencias con Módulos 01 y 02

Ninguna sorpresa nueva más allá de lo ya listado: RBAC (patrón de
permisos + `.view` verificado en runtime), aislamiento por empresa y por
local (`user_locations`), convención de paginación, `client_request_id`
para idempotencia, `SELECT FOR UPDATE`/`UPDATE` condicional para
concurrencia, catálogo de motivos (`cancellation_reasons`) si se decide
reutilizarlo para pagos anulados. Todo esto ya está construido y probado
— este módulo lo consume, no lo rediseña.

---

## 9. Propuesta de alcance MVP (A/B/C — propuesta, no decisión cerrada)

**A — Imprescindible para cerrar una venta:**
- Registrar un pago (monto, medio de pago) contra una orden `servida`.
- Transición `servida → cerrada`.
- Prevención de doble cobro (concurrencia, §7).
- Permiso + auditoría (acción financiera, siempre sensible).

**B — Necesario para una Caja funcional (no bloquea cerrar una venta
individual, pero sin esto "Caja" es solo un botón de cobro suelto):**
- Apertura/cierre de turno (`cash_sessions`), con fondo inicial.
- Pagos múltiples/divididos por orden (varios medios de pago).
- Pagos parciales.
- Vínculo pago↔terminal (`pos_terminals`).
- Movimientos manuales (ingresos/egresos/retiros) dentro de un turno.
- Arqueo (efectivo esperado vs. contado, diferencia).
- Historial/listado de pagos y cierres.

**C — Futuro, no se construye ahora:**
- Conciliación bancaria automática (`payment_reconciliations` con
  integración real a Transbank/Getnet/etc.) — **exactamente como pediste,
  no invento ninguna integración**, esto queda documentado como capa
  futura separada.
- División de cuenta por comensal (ya diferida desde el propio Módulo 02).
- Reportes financieros avanzados / cierre de caja consolidado
  multi-turno.
- Propinas distribuidas al staff.

**La pregunta que determina si `cash_sessions` es A o B, no la respondo
yo:** ¿un pago puede registrarse sin un turno de caja abierto, o el
sistema exige abrir turno antes de poder cobrar el primer pedido del día?
Si la respuesta es "exige turno abierto", `cash_sessions` pasa de B a A
— sin eso, no se puede cobrar nada. Es la decisión más importante de esta
sección (§11).

---

## 10. Funcionalidades futuras (detalle de la categoría C)

Ya cubierto en §9-C. Se agrega solo si en tu revisión aparece algo más
que quieras dejar explícitamente diferido — no invento más categorías.

---

## 11. Decisiones que necesito que tomes

Ordenadas por impacto:

**D1 — La más importante, y es de verificación, no de negocio: el
comportamiento real del DELETE de variantes (G2).** Necesito que le
pidas a Codex que confirme si la FK de `order_items.product_variant_id`
tiene `ON DELETE RESTRICT` (protección real ya existente aunque nadie la
haya diseñado a propósito) o si el DELETE físico sigue siendo un riesgo
activo hoy. Esto no lo resuelvo yo por mi cuenta — condiciona si hay que
arreglar algo *antes* de construir Caja o si ya está mitigado.

**D2 — ¿Caja exige un turno abierto para poder cobrar?** Determina si
`cash_sessions` es alcance A o B (§9). Recomiendo que sí lo exija — es el
equivalente real de que un cajero "abra su caja" antes de empezar a
cobrar, y evita pagos huérfanos sin ningún responsable de turno asociado.

**D3 — ¿Se permiten pagos parciales/múltiples en el MVP, o un pago único
cierra la orden completa?** Afecta directamente el modelo de datos
(`payments` como N por orden vs. 1 a 1) y toda la lógica de concurrencia
de §7.

**D4 — ¿El registro del pago y el cierre de la orden son la misma
acción, o dos pasos separados?** (ej. "agregar un pago parcial" sin
cerrar todavía, vs. "cobrar y cerrar" en un solo botón cuando el monto
cubre el total).

**D5 — ¿Quién puede cobrar?** El Módulo 02 le dio a CAJERO y GARZÓN
permisos idénticos (ambos podían crear/gestionar órdenes). ¿Esa simetría
se mantiene en Caja, o el manejo de dinero se restringe a CAJERO/GERENTE/
ADMIN, dejando a GARZÓN fuera? Recomiendo restringir — tomar pedidos y
manejar dinero son responsabilidades distintas en la mayoría de los
restaurantes reales, aunque el rol se llame igual.

**D6 — ¿`orders.descuento_total`/`propina_total` se escriben desde este
módulo?** (G3). Si no es acá, ¿dónde? No puede seguir sin dueño
indefinidamente.

**D7 — ¿Se registra "vuelto/cambio" en pagos en efectivo?** Un pago en
efectivo de $10.000 contra una cuenta de $8.500 típicamente implica
devolver $1.500 — ¿el sistema lo registra explícitamente, o el monto del
pago siempre debe ser exacto (el cajero calcula el vuelto mentalmente,
sin que el sistema lo sepa)?

**D8 — ¿Se anula un pago ya registrado?** Si un cajero se equivoca de
medio de pago o monto, ¿existe una vía de anular/corregir un pago
individual sin anular la orden completa (que ya tiene su propio flujo en
Módulo 02), o un pago mal registrado se corrige únicamente por soporte/
ajuste manual fuera del sistema?

---

Con tus respuestas a D1-D8 (y la verificación de D1 contra el código
real), preparo la especificación Code-Ready del Módulo 03 — mismo proceso
que los dos módulos anteriores.
