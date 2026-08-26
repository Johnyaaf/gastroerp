# GastroERP — Módulo 03: Caja / Cobros / Cierre (Backend)

**Versión:** 1.6 — Ajustes mínimos pre-frontend: propina real (§D, §F.6,
§F.4b), desglose de turno (§H), GAP de descuento documentado (§F.6b),
primera caja de una empresa confirmada (§H)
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
- `propina NUMERIC(12,2) NOT NULL DEFAULT 0` — **v1.6, §F.4b.** Monto de
  propina de ESE pago, independiente de `monto`/`monto_recibido`/`vuelto`.
  Ver §F.4b para la regla completa (qué es, cómo se relaciona con el
  cuadre y con el arqueo).
- `created_at`, `updated_at`

### `cash_movements`
Sin cambios respecto al diseño de Fase 0: `id UUID PK`, `cash_session_id
FK`, `tipo` (`ingreso, egreso, retiro`), `monto`, `motivo TEXT`,
`usuario_id FK`, `created_at`.

### Cambios a entidades existentes
- `orders.propina_total`: escrito por primera vez en v1.6 (§F.4b) —
  `SUM(payments.propina)` de los pagos activos (`anulado = false`) de la
  orden, recalculado en cada alta/anulación de pago (mismo patrón que
  `orders.total` vía `_recalculate_total`, Módulo 02). Server-computed,
  nunca aceptado directo del cliente.
- `orders.descuento_total`: **sigue sin mecanismo de escritura — GAP
  abierto, ver §F.6b.** No se implementa en v1.6 por falta de una regla de
  negocio definida (no hay especificación de cómo se calcula/aplica un
  descuento); el frontend de Caja no lo necesita para su alcance actual.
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
4b. **Propina — concepto monetario independiente de la venta (v1.6, gap
   real cerrado antes del frontend de Caja):**
   - **Qué es:** un monto adicional que el cliente entrega al momento del
     pago, que **no** es parte del precio de los productos vendidos.
   - **Monto de venta vs. propina vs. total cobrado:** `payments.monto` es
     el **monto de venta** — el único valor que participa del cuadre
     (`SUM(payments.monto WHERE anulado=false) == orders.total`, regla F.2,
     sin cambios). `payments.propina` es la **propina** — un campo
     separado, capturado en la misma request de `POST
     /orders/{id}/payments` (mismo permiso `payments.create`, no hay
     permiso nuevo). El **total efectivamente cobrado** en esa transacción
     es `monto + propina`, pero ese total combinado **no se persiste como
     tal** — se deriva sumando los dos campos cuando hace falta mostrarlo;
     lo que la base de datos guarda siempre son los dos valores por
     separado.
   - **Nunca participa del cuadre:** `monto_recibido`, `vuelto` y el saldo
     pendiente de la orden (§F.3) se calculan exactamente igual que si la
     propina no existiera — la propina no se resta ni se suma a esos
     campos, es aditiva y ajena a esa aritmética.
   - **Nunca participa del arqueo de caja:** decisión explícita del
     Product Owner — `cash_sessions.efectivo_esperado` (§F.7) sigue
     sumando solo `payments.monto` en efectivo; `payments.propina` nunca
     entra a ese cálculo, sin importar el medio de pago. La propina no es
     responsabilidad del cajón.
   - **`orders.propina_total`:** suma de `payments.propina` de los pagos
     activos (`anulado = false`) de esa orden — recalculada server-side en
     cada alta o anulación de pago, igual que `orders.total`. Permite
     obtener el total de propinas de una orden sin agregar sobre
     `payments` cada vez; el total de propinas de un período o separado
     por medio de pago se obtiene agregando sobre `payments` (vía
     `GET /cash-sessions/{id}/payments`, §H) — no existe un reporte
     agregado server-side nuevo en este incremento (ver §H).
   - **Validación:** `propina >= 0` (rechazo 422 si es negativa). No tiene
     tope — no se capa contra ningún saldo, a diferencia de `monto`.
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
6. **Propina (D6):** implementada en v1.6 — ver regla 4b arriba para el
   detalle completo (qué es, cómo se almacena, cómo se relaciona con
   `payments`, diferencia venta/propina/total cobrado).
6b. **Descuento (D6) — GAP ABIERTO, sin implementar (v1.6):**
   `orders.descuento_total` sigue existiendo en el schema pero **sin
   ningún mecanismo de escritura** — sigue siempre en `0`. Se evaluó
   implementarlo en este incremento junto con la propina y se decidió NO
   hacerlo, por dos razones: (1) no existe ninguna regla de negocio
   definida sobre cómo se calcula o aplica un descuento (¿porcentaje?
   ¿monto fijo? ¿por ítem o por orden? ¿requiere motivo/autorización como
   una cancelación? — ninguna de estas preguntas está resuelta en ninguna
   especificación previa); (2) el alcance actual del frontend de Caja no
   lo necesita para operar. Implementar un mecanismo sin una regla de
   negocio cerrada sería inventar una decisión de producto no autorizada.
   **Queda pendiente:** definir la regla de descuento como una decisión de
   producto explícita, en un incremento futuro, antes de escribir código.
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
| `payments.create` | Registrar un pago contra una orden (incluida la propina, v1.6 §F.4b — misma request, mismo permiso, sin código nuevo) |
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
GET    /api/v1/cash-sessions/{id}/payments          (cash_sessions.view)  [v1.6]
GET    /api/v1/cash-sessions/{id}/movements         (cash_sessions.view)  [v1.6]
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

**Desglose de turno — gap real cerrado antes del frontend de Caja
(v1.6):** `POST /cash-sessions/{id}/close` sigue devolviendo exactamente
el mismo `CashSessionResponse` de siempre (efectivo_esperado/
efectivo_contado/diferencia/estado/timestamps/usuario) — **no se modificó
ese contrato**, ya estaba testeado y en uso. En su lugar se agregaron dos
`GET` nuevos, listas planas paginadas (mismo sobre `Page[T]` que el resto
del sistema, `limit`/`offset` estándar), gateados por el mismo
`cash_sessions.view` que ya protege el resto de las consultas de turno —
sin permiso nuevo:
- `GET /cash-sessions/{id}/payments` → `Page[PaymentResponse]` (incluye
  `propina` por pago, §F.4b). El frontend arma el desglose por medio de
  pago y el total de propinas separado agregando client-side sobre esta
  lista — mismo criterio ya usado en el POS de Módulo 02 para
  mesa↔orden, no se inventa un DTO de resumen agregado server-side.
- `GET /cash-sessions/{id}/movements` → `Page[CashMovementResponse]`
  (tipo, monto, motivo, fecha/hora, usuario). Antes de v1.6 **no existía
  ningún GET** para consultar movimientos de un turno — solo el `POST`
  de alta.

Ambos son consultables en cualquier momento del ciclo de vida del turno
(abierto o cerrado), así que ya cubren el caso "resumen antes/durante el
cierre" sin depender de que el turno esté cerrado primero.

**Primera caja de una empresa — confirmado, sin cambios de backend
(v1.6):** una empresa nueva arranca con cero filas en `cash_registers` (no
hay seed automático, decisión explícita — cada empresa configura sus
propias cajas). `GET/POST /cash-registers` (gateados por
`cash_registers.view`/`.manage`, ya existentes desde el Incremento 1 de
Caja) son suficientes para que un usuario autorizado cree la primera caja
real de su empresa — verificado por la cobertura de tests ya existente
(`tests/api/test_cash_registers.py::test_admin_crea_caja`, que arranca
desde una empresa recién creada, sin ninguna caja previa). **Pendiente
solo del lado del frontend:** la pantalla de Caja debe mostrar un estado
vacío explícito — "No hay cajas configuradas → Crear caja" — cuando
`GET /cash-registers` devuelve `total: 0`, en vez de asumir que siempre
existe al menos una.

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

**CODE-READY, backend cerrado (v1.6).** `payments.void_after_close` quedó
cerrado como exclusivo de ADMIN. El preset exacto de GARZÓN en §G quedó
confirmado (cobra y cierra, no abre/gestiona turno).

**Ajustes mínimos v1.6 (auditoría pre-frontend, 3 gaps reales cerrados,
1 documentado como GAP abierto):**
1. Propina (§F.4b) — cerrado. `payments.propina` + `orders.propina_total`
   recalculado, independiente del cuadre y del arqueo (decisión explícita
   del Product Owner).
2. Descuento (§F.6b) — **GAP abierto, intencional.** Sin regla de negocio
   definida, no se implementó. `orders.descuento_total` sigue en `0`
   siempre.
3. Desglose de turno (§H) — cerrado. `GET /cash-sessions/{id}/payments` y
   `GET /cash-sessions/{id}/movements`, sin modificar el contrato de
   `POST /{id}/close`.
4. Primera caja de una empresa (§H) — confirmado sin cambios de backend;
   pendiente solo el estado vacío del frontend.

Con esto, el backend de Caja queda validado para autorizar la
especificación Code-Ready del frontend — pendiente de esa validación
explícita antes de iniciarla.