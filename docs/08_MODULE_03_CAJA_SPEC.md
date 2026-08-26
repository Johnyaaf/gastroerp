# GastroERP — Módulo 03: Caja / Cobros / Cierre (Backend)

**Versión:** 1.5 — FINAL backend, con payments[] agregado a OrderDetailResponse
**Depende de:** `AUDITORIA_MODULO_03_CAJA.md` v0.3 (cerrada, D1-D8
resueltas), `06_MODULE_02_SPEC.md` v1.5, `02_ARCHITECTURE.md`,
`03_DATABASE.md`.
**Estado:** Especificación de **backend**. El frontend se especifica
aparte, después de validar contra PostgreSQL real — mismo patrón que
`06`→`07` en el Módulo 02.
**No autoriza desarrollo todavía** — pendiente de tu revisión final.

---

## A. Objetivo

Cerrar el ciclo comercial que el Módulo 02 dejó abierto en `servida`:
turnos de caja, registro de pagos (únicos o parciales, con propina y
vuelto), y cierre real de la orden con cuadre obligatorio.

## B. Alcance

`cash_registers`, `cash_sessions`, `payments`, `cash_movements`. Activa
`tables.estado = en_pago` (reservado desde el Módulo 02, nunca usado).
Escribe `orders.descuento_total`/`propina_total` por primera vez. Produce
la única transición real a `orders.estado_servicio = cerrada` que existe
en todo el sistema.

## C. Fuera de alcance (explícito)

Conciliación bancaria automática / integración con Transbank-Getnet-etc.
(`payment_reconciliations` queda documentada como diseño futuro, no se
construye). División de cuenta por comensal. Reportes financieros
avanzados / cierre consolidado multi-turno. Propinas distribuidas al
staff. Cualquier lógica de Inventario/Recetas (sigue sin existir).

---

## D. Entidades y modelo de datos

### `cash_registers`
Caja física/lógica de un local — permite más de una caja simultánea por
local si el restaurante real lo necesita (ej. barra + salón).
- `id UUID PK`, `company_id FK`, `location_id FK`, `nombre`, `activo BOOLEAN`

### `cash_sessions` (turno)
- `id UUID PK`, `cash_register_id FK`
- `usuario_apertura_id FK`, `fondo_inicial NUMERIC`
- `abierta_en TIMESTAMP`, `cerrada_en TIMESTAMP NULLABLE`
- `usuario_cierre_id FK NULLABLE`
- `efectivo_esperado NUMERIC NULLABLE` (calculado al cerrar: fondo inicial
  + pagos en efectivo del turno + ingresos manuales - egresos/retiros)
- `efectivo_contado NUMERIC NULLABLE` (lo que el cajero cuenta físicamente)
- `diferencia NUMERIC NULLABLE` (`efectivo_contado - efectivo_esperado`)
- `estado` (`abierta, cerrada`)
- **Regla (D2):** no puede haber dos `cash_sessions` en `estado = abierta`
  para la misma `cash_register_id` simultáneamente — mismo patrón de
  `UPDATE ... WHERE estado = 'libre'` condicional ya usado para mesas.

### `payments`
- `id UUID PK`, `order_id FK`, `cash_session_id FK` — **NOT NULL, no
  opcional** (D2: todo pago requiere turno abierto).
- `payment_method_id FK`, `pos_terminal_id FK NULLABLE`
- `usuario_id FK` — **NOT NULL** (D5: quién cobró, siempre explícito).
- `monto NUMERIC` — el monto aplicado al total de la orden (lo que cuenta
  para el cuadre).
- `monto_recibido NUMERIC NULLABLE`, `vuelto NUMERIC NULLABLE` — **nuevo
  respecto al diseño de Fase 0 (D7):** solo aplican a pagos en efectivo.
  `vuelto = monto_recibido - monto`, calculado por el backend, nunca
  enviado por el cliente como valor de confianza — el cliente manda
  `monto_recibido`, el servidor calcula `monto` (capado al saldo
  pendiente de la orden) y `vuelto`.
- `numero_operacion`, `codigo_autorizacion`, `referencia_transferencia`
  (nulables según medio de pago, sin cambios respecto a Fase 0)
- `cancellation_reason_id FK NULLABLE`, `cancelacion_detalle TEXT
  NULLABLE` — **nuevo respecto a Fase 0:** un pago anulado (D8) necesita
  motivo, mismo catálogo ya usado en Módulos 01/02, no una tabla nueva.
- `anulado BOOLEAN DEFAULT false`, `anulado_en`, `anulado_por FK NULLABLE`
- `created_at`, `updated_at`

### `cash_movements`
Sin cambios respecto al diseño de Fase 0: `id UUID PK`, `cash_session_id
FK`, `tipo` (`ingreso, egreso, retiro`), `monto`, `motivo TEXT`,
`usuario_id FK`, `created_at`.

### Cambios a entidades existentes
- `orders.descuento_total`/`propina_total`: siguen existiendo tal cual
  (Módulo 02), este módulo es el primero en escribirlos (D6).
- `tables.estado = en_pago`: se activa por primera vez (§E).
- Ningún cambio de schema a `payment_methods` (company-scoped, confirmado,
  no se reabre) ni a `pos_terminals` (ya location-scoped y con
  aislamiento correcto desde el Módulo 02).

---

## E. Estados y transiciones

### `cash_sessions.estado`
`abierta` (al crear, `UPDATE` condicional evita doble apertura de la
misma caja) → `cerrada` (acción explícita, calcula `efectivo_esperado`,
recibe `efectivo_contado` del cajero, calcula `diferencia`).

### `payments`
No tiene máquina de estados propia — existe (`anulado = false`) o está
`anulado = true`. Un pago anulado **nunca se borra**, mismo principio ya
aplicado en todo el sistema.

### `orders.estado_servicio` — activa la transición reservada
`servida → cerrada`: **acción explícita del cajero (D4), bloqueada por el
backend si `SUM(payments.monto WHERE anulado = false) != orders.total`**
(cuadre exacto, no "suficiente"). Mismo bloqueo transaccional ya
establecido (`SELECT ... FOR UPDATE` sobre la orden).

`cerrada → servida`: **única reversión que existe en el módulo**,
disparada automáticamente al anular un pago que rompe el cuadre de una
orden ya cerrada (D8, consecuencia lógica ya explicada en la auditoría).
No es una acción que el usuario elija — es consecuencia directa de anular
un pago.

### `tables.estado`
`ocupada → en_pago`: al registrar el **primer pago** de la orden (no al
cerrarla — el momento en que empieza el cobro es cuando la mesa deja de
estar "en servicio normal"). `en_pago → libre`: al llegar la orden a
`cerrada`. **Caso borde documentado, no resuelto con lógica automática:**
si se anula un pago y la orden vuelve a `servida` después de que la mesa
ya se liberó y potencialmente se reasignó, el sistema **no** intenta
revertir el estado de la mesa automáticamente — sería más riesgoso que
útil (la mesa pudo haberse reocupado en el ínterin). Esto queda como una
situación que requiere intervención de GERENTE/ADMIN, coherente con que
anular un pago de una orden cerrada ya es una acción restringida (§G).

---

## F. Reglas de negocio

1. **Turno obligatorio (D2):** ningún pago se registra sin
   `cash_session_id` de una sesión en `estado = abierta`. Verificado en la
   misma transacción del pago.
1b. **Guard de desactivación (nuevo, gap real encontrado al cerrar el
   CRUD de `cash_registers`):** no se puede desactivar una
   `cash_register` que tiene una `cash_session` en `estado = abierta` —
   mismo patrón ya existente para `kitchen_stations`
   (`04_MODULE_01_SPEC.md §D.11`, "no desactivar una estación con
   productos activos sin reubicarlos primero"). Sin este guard, quedaría
   una caja inactiva con un turno abierto colgando, justo antes de que
   este módulo agregue pagos reales sobre esos turnos.
2. **Cuadre exacto para cerrar (D4):** `orders.close` recalcula
   `SUM(payments.monto)` bajo `SELECT FOR UPDATE` y rechaza (422) si no
   coincide exacto con `orders.total`.
3. **Pagos parciales y múltiples (D3):** una orden puede tener N pagos
   antes de cerrarse. Cada alta de pago se valida contra el saldo
   pendiente (`orders.total - SUM(pagos activos)`) — un pago no puede
   exceder el saldo pendiente en la porción que se aplica al total
   (el excedente en efectivo es vuelto, D7, no un pago de más).
4. **Vuelto calculado por el servidor (D7):** el cliente nunca envía
   `monto` directamente para pagos en efectivo — envía `monto_recibido`,
   el servidor calcula `monto` (capado al saldo pendiente) y `vuelto`.
   Para medios no efectivo, `monto_recibido = monto`, `vuelto` siempre 0.
5. **Anulación de pago (D8), escalada por severidad:** requiere motivo
   (`cancellation_reason_id`) en ambos casos. Si el pago pertenece a una
   orden **todavía `servida`** (no cerrada), anularlo solo requiere
   `payments.void` (GERENTE/ADMIN). Si el pago pertenece a una orden **ya
   `cerrada`**, anularlo requiere `payments.void_after_close`
   (**exclusivo de ADMIN**) — porque esa anulación reabre la orden a
   `servida` automáticamente, en la misma transacción, deshaciendo un
   cierre que un cajero o garzón ya había completado. Nunca queda una
   orden `cerrada` con un cuadre falso, y nunca la reabre nadie por debajo
   de ADMIN.
5b. **Anulación de orden completa bloqueada por pagos activos (nuevo, gap
   real encontrado al cerrar el Incremento 2, decisión tomada):**
   `cancel_order` (Módulo 02) debe **rechazar** la anulación (409/422) si
   la orden tiene algún `payment` en `anulado = false`. A diferencia de
   los `order_items` pendientes (que sí se cancelan en cascada al anular
   la orden, decisión ya cerrada del Módulo 02), un pago es dinero real —
   no se anula automáticamente como efecto secundario de otra acción. El
   camino correcto es: anular los pagos activos primero (§F.5), y recién
   entonces anular la orden. Esto es una modificación puntual a
   `cancel_order`, ya existente en el Módulo 02 — no se reabre ningún
   otro comportamiento de esa función.
6. **Propina y descuento (D6):** se capturan como parte del flujo de
   cobro, a nivel de orden (`orders.propina_total`/`descuento_total`) —
   **decisión de implementación pendiente, no de negocio:** si se editan
   junto con el primer pago o en un paso separado antes de empezar a
   pagar, es un detalle de UX que se resuelve en la especificación de
   frontend, no aquí.
7. **Cierre de turno y arqueo:** al cerrar una `cash_session`,
   `efectivo_esperado` se calcula server-side (fondo inicial + pagos en
   efectivo del turno + ingresos - egresos/retiros) — nunca se confía en
   un cálculo enviado por el cliente. `diferencia` se calcula igual,
   nunca se acepta del cliente.
8. **Aislamiento por empresa y por local:** sin cambios respecto al
   patrón ya establecido — `cash_registers`/`cash_sessions` son
   location-scoped, mismo criterio ya aplicado a mesas/estaciones.
9. **Historial nunca se destruye:** ningún pago, movimiento o sesión de
   caja se borra físicamente — mismo principio de todo el sistema.

---

## G. Permisos (RBAC)

10 códigos (**corregido: eran 8, se agregan `cash_registers.view` y
`cash_registers.manage`** — gap real encontrado al cerrar el Incremento
1: sin ellos, no existe ninguna vía de crear una caja real, y
`POST /cash-sessions` queda inutilizable en producción), con el mismo
criterio de escalamiento por severidad ya usado en Módulo 02:

| Código | Acción |
|---|---|
| `cash_sessions.open` | Abrir turno de caja |
| `cash_sessions.close` | Cerrar turno de caja (con arqueo) |
| `cash_sessions.view` | Ver turnos y su historial |
| `cash_sessions.manage_movements` | Registrar ingresos/egresos/retiros manuales |
| `payments.create` | Registrar un pago contra una orden |
| `payments.void` | Anular un pago de una orden que **todavía no está `cerrada`** (sigue acumulando pagos parciales en `servida`) |
| `payments.void_after_close` | **Nuevo, escalado.** Anular un pago de una orden que **ya está `cerrada`** — esto reabre la orden a `servida` (§E/§F.5), es la acción más sensible del módulo: deshace un cierre que un cajero o garzón ya había completado. **Exclusivo de ADMIN, ni siquiera GERENTE** — decisión explícita del Product Owner, distinta al resto de las anulaciones sensibles del sistema (que hasta ahora siempre incluían GERENTE). |
| `orders.close` | Cerrar una orden (`servida → cerrada`) |
| `cash_registers.view` | **Nuevo, gap real encontrado al cerrar el Incremento 1.** Ver cajas configuradas de un local. |
| `cash_registers.manage` | **Nuevo.** Crear, editar y desactivar cajas — sin esto, `POST /cash-sessions` es inutilizable en producción (no hay ninguna caja real que abrir). |

**Preset propuesto por rol** (mismo criterio de siembra ya establecido):

| Rol | Permisos |
|---|---|
| ADMIN | Los 10 |
| GERENTE | Los 9 restantes — **sin `payments.void_after_close`** |
| CAJERO | `cash_registers.view, cash_sessions.open, cash_sessions.close, cash_sessions.view, cash_sessions.manage_movements, payments.create, orders.close` — sin ningún permiso de anulación de pago, sin `cash_registers.manage` |
| GARZÓN | `payments.create, orders.close, cash_sessions.view` — propuesto, confirmado en la ronda anterior |
| COCINA, BODEGA | Ninguno |

---

## H. API (borrador de endpoints, no de contratos de request/response —
esos se verifican contra OpenAPI real después de implementado, mismo
proceso que Módulo 02)

```
GET    /api/v1/cash-registers                      (cash_registers.view)
POST   /api/v1/cash-registers                       (cash_registers.manage)
PATCH  /api/v1/cash-registers/{id}                    (cash_registers.manage)
POST   /api/v1/cash-registers/{id}/activate
POST   /api/v1/cash-registers/{id}/deactivate
POST   /api/v1/cash-sessions                       (cash_sessions.open)
POST   /api/v1/cash-sessions/{id}/close             (cash_sessions.close)
GET    /api/v1/cash-sessions                        (cash_sessions.view)
GET    /api/v1/cash-sessions/{id}
POST   /api/v1/cash-sessions/{id}/movements         (cash_sessions.manage_movements)
POST   /api/v1/orders/{id}/payments                 (payments.create)
POST   /api/v1/orders/{id}/payments/{payment_id}/void  (payments.void o payments.void_after_close, según §F.5)
POST   /api/v1/orders/{id}/close                    (orders.close)
```

**Corrección — gap real encontrado al cerrar el Incremento 3:**
`OrderDetailResponse` (Módulo 02, `GET /orders/{id}`, `POST /orders`,
`POST /orders/{id}/cancel`) debe extenderse con `payments:
list[PaymentResponse]`, igual que ya incluye `items[]`. Sin esto, el
frontend de Caja no tiene forma de listar (y por lo tanto anular) los
pagos de una orden fuera del momento exacto en que se creó cada uno — un
refresh de página o un segundo dispositivo pierden el `payment_id`
necesario para `POST .../payments/{payment_id}/void`. No se agrega un
endpoint separado (`GET /orders/{id}/payments`) — se extiende la
respuesta ya existente, misma simetría que `items[]`. Es una modificación
puntual al schema de respuesta de un endpoint del Módulo 02, no una tabla
ni una regla de negocio nueva.

`GET /cash-registers` sigue el patrón CRUD estándar del Módulo 01
(`payment_methods`/`kitchen_stations`) — mismo formulario en drawer, mismo
patrón de activar/desactivar. No es una pantalla nueva desde cero, es el
mismo componente reutilizado con otra entidad.

---

## I. Auditoría

Se audita: apertura y cierre de turno (con `diferencia` si la hay),
anulación de pago (con motivo), cierre de orden. No se audita como evento
separado el alta de un pago normal (el propio registro del pago, con
`usuario_id` obligatorio, ya es su historial).

---

## J. Validaciones y casos límite

- Registrar un pago sin turno abierto → rechazado (422).
- Registrar un pago que excede el saldo pendiente (fuera del caso de
  vuelto en efectivo) → rechazado.
- Cerrar una orden sin cuadre exacto → rechazado (422), con el saldo
  pendiente/excedente informado.
- Cerrar dos veces la misma orden → 409 (mismo patrón que anular una
  orden ya anulada, Módulo 02).
- Anular un pago ya anulado → rechazado.
- Cobrar una orden `anulada` (Módulo 02) o no `servida` → rechazado, no
  existe ningún camino.
- Abrir un turno cuando ya hay uno abierto en la misma caja → 409.
- Cerrar un turno con pagos de otra sesión mezclados → estructuralmente
  imposible, `payments.cash_session_id` ata cada pago a su sesión.

---

## K. Criterios de aceptación (representativos)

```
DADO una orden SERVIDA con total $10.000
CUANDO se registra un pago único de $10.000 en efectivo con
  monto_recibido $10.000
ENTONCES el pago queda con monto=$10.000, vuelto=$0, y la orden puede
  cerrarse.

DADO la misma orden
CUANDO el pago es en efectivo con monto_recibido $15.000
ENTONCES el pago queda con monto=$10.000 (capado al total), vuelto=$5.000,
  calculados por el servidor, no enviados por el cliente.

DADO una orden con dos pagos parciales que suman exactamente el total
CUANDO el cajero intenta cerrarla
ENTONCES el cierre se acepta.

DADO una orden con pagos que suman menos del total
CUANDO el cajero intenta cerrarla
ENTONCES el cierre se rechaza (422), informando el saldo pendiente.

DADO una orden CERRADA con un único pago que cubría el total exacto
CUANDO un GERENTE intenta anular ese pago
ENTONCES el sistema rechaza la operación — anular un pago de una orden
  ya cerrada requiere payments.void_after_close, exclusivo de ADMIN,
  GERENTE no alcanza.

DADO la misma orden CERRADA
CUANDO un ADMIN anula ese pago con motivo
ENTONCES el pago queda anulado, y orders.estado_servicio vuelve
  automáticamente a SERVIDA, en la misma transacción.

DADO una orden SERVIDA (todavía no cerrada) con un pago parcial
CUANDO un GERENTE anula ese pago con motivo
ENTONCES la anulación se acepta (payments.void alcanza, la orden no
  estaba cerrada — no hace falta escalar a ADMIN).

DADO un GARZÓN
CUANDO intenta anular cualquier pago, esté la orden cerrada o no
ENTONCES el sistema rechaza la operación (ni payments.void ni
  payments.void_after_close están en su preset).

DADO una caja con un turno ya abierto
CUANDO se intenta abrir un segundo turno en la misma cash_register
ENTONCES el sistema responde 409.
```

---

## L. Estrategia de tests

Mismo estándar riguroso ya aplicado en Módulos 01/02: dominio (cálculo de
vuelto, cálculo de cuadre), aplicación (casos felices + violaciones de
cada regla de §F, contra PostgreSQL real), API (contrato + 4xx de §J),
permisos (los 8 códigos, incluida la distinción exacta entre
`payments.void` y `payments.void_after_close` — GERENTE debe poder anular
un pago de una orden `servida` pero no de una `cerrada`, ADMIN puede
ambas), auditoría, y **concurrencia obligatoria, con los escenarios ya
identificados en la auditoría §7**: apertura simultánea de turno en la
misma caja, cierre simultáneo de la misma orden desde dos dispositivos,
pago concurrente con anulación de orden en paralelo.

---

## M. Datos semilla

Ninguno nuevo más allá de agregar los 8 permisos al catálogo global (con
sincronización a ADMIN de empresas existentes, regla ya establecida).

---

## N. Incrementos propuestos para Codex

1. `cash_registers` + `cash_sessions` + `cash_movements`: modelo,
   migración, apertura/cierre de turno con concurrencia protegida,
   movimientos manuales, permisos de este bloque, tests.
2. **CRUD de `cash_registers`** (gap real encontrado al cerrar el
   Incremento 1 — sin esto, `POST /cash-sessions` es inutilizable en
   producción): `cash_registers.view`/`.manage`, patrón CRUD estándar
   del Módulo 01, va primero en este incremento porque todo lo demás
   depende de que exista al menos una caja real. Luego: `payments`:
   modelo, migración, registrar pago (con cálculo de vuelto server-side),
   validación de cuadre, `orders.close` (con el bloqueo de cuadre exacto),
   activación de `tables.estado = en_pago`, tests.
3. Anulación de pago (con motivo, reversión automática `cerrada→servida`
   cuando corresponda), permisos restringidos, tests.
4. Frontend de Caja — se especifica aparte después de validar los 3
   incrementos de backend, mismo patrón `06`→`07`.

---

## O. Confirmación

**CODE-READY: casi.** `payments.void_after_close` ya quedó cerrado como
exclusivo de ADMIN (decisión explícita). Queda una sola nota sin cerrar
por decisión literal: el preset exacto de GARZÓN en §G (propuesto:
cobra y cierra, pero no abre/gestiona turno) — confírmalo o ajústalo, y
con eso la especificación queda 100% cerrada para autorizar a Codex.