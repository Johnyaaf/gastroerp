# GastroERP — Auditoría y Diseño del Módulo 02: Ventas / POS / Órdenes / Comandas

**Versión:** 0.2 — CERRADA. Las decisiones de §14 fueron aprobadas por el
Product Owner. **Este documento queda como registro histórico del
razonamiento; la fuente de verdad vigente es `06_MODULE_02_SPEC.md`.**
No usar este documento para implementar — solo para entender por qué se
tomó cada decisión.

---

## 0. Marco de esta auditoría

`03_DATABASE.md` ya contiene un diseño de `orders`, `order_items`,
`order_item_modifiers`, `tables.estado`, `kitchen_tickets`, `payments` y
`cash_sessions` — pero es diseño **especulativo de Fase 0**, escrito antes
de que existiera una sola línea de código, nunca contrastado contra las
decisiones reales que fuimos tomando durante el Módulo 01 (RBAC de 24
permisos verificados en runtime, rol único por usuario, convención de
paginación, rol company-scoped, etc.). Esta auditoría cumple dos funciones
a la vez: diseñar lo que falta y **auditar lo que ya estaba escrito** contra
la realidad actual del sistema.

Marco explícito para no adelantarme a nada: **este módulo no incluye Caja
como sistema completo** (turnos, arqueo, fondo inicial) ni **Inventario/
Recetas** (consumo real de insumos). Donde el flujo de negocio los toca
("cobrar/cerrar", "descuenta inventario al enviar comanda"), lo señalo como
límite del módulo y decisión pendiente, no lo resuelvo inventando.

---

## 1. Entidades necesarias

| Entidad | Estado | Acción en Módulo 02 |
|---|---|---|
| `orders` | Diseñada en Fase 0, nunca implementada | Construir, con correcciones (ver §3) |
| `order_items` | Diseñada en Fase 0, nunca implementada | Construir, con correcciones |
| `order_item_modifiers` | Diseñada en Fase 0, nunca implementada | Construir tal cual, sin cambios |
| `tables` | **Ya existe y está en producción** (Módulo 01) | Reutilizar; el campo `estado` existe en el schema pero el frontend del Módulo 01 lo muestra solo de lectura — Módulo 02 lo activa de verdad |
| `kitchen_tickets` | Diseñada en Fase 0 | **Decisión pendiente** — ver §9, puede diferirse |
| `cancellation_reasons` | **Ya existe y está en producción** (Módulo 01, Bloque 3) | Reutilizar tal cual — `order_items.cancellation_reason_id` apunta ahí |
| `payments`, `cash_sessions`, `cash_movements`, `payment_reconciliations`, `cash_registers` | Diseñadas en Fase 0 | **Fuera de alcance de este módulo** — pertenecen al Módulo de Caja (ver §14.A, decisión de límite) |
| `recipes`, `recipe_items`, `inventory_movements` | Diseñadas en Fase 0, sin implementar | Fuera de alcance — `order_items.recipe_id` queda `NULL` siempre en este módulo (ver §10) |

**No creo ninguna entidad que no esté ya en `03_DATABASE.md` o justificada
explícitamente abajo** — donde hago falta algo nuevo, lo marco como
propuesta a aprobar, no como hecho consumado.

---

## 2. Relaciones

```
locations 1--N tables
locations 1--N orders
tables 0..1--N orders (una mesa puede tener historial de muchas órdenes;
                        ver §14.C sobre si puede tener más de una ABIERTA
                        a la vez — no asumido, pendiente)
orders 1--N order_items
order_items N--1 products
order_items N--0..1 product_variants
order_items N--0..1 recipes (NULL en este módulo, ver §10)
order_items N--0..1 cancellation_reasons
order_items 1--N order_item_modifiers
order_item_modifiers N--1 modifiers
orders N--1 users (garzón/cajero responsable, vía users.role_id ya
                    existente — sin tabla nueva)
```

**Corrección respecto al diseño de Fase 0:** el diagrama original no incluía
`order_items → recipes`. Sí está en el detalle de la tabla, lo agrego al
diagrama para que quede explícito.

---

## 3. Reglas de negocio

Ya estaban definidas en `01_PRODUCT_REQUIREMENTS.md §4` (la tabla completa
de cuándo se descuenta inventario, qué pasa al cancelar/modificar/devolver).
**Corrección obligatoria: esa tabla se escribió asumiendo que el módulo de
Inventario ya existiría.** Como no existe, cada regla que menciona
movimientos de inventario queda **suspendida sin efecto real** en este
módulo — se mantiene la estructura de datos (`cancellation_reason_id`,
el flujo de cancelación con motivo) por valor de reporting y porque no hay
costo de mantenerla, pero no dispara ningún movimiento real:

| Evento | Diseño original (asumía Inventario) | Ajuste real para Módulo 02 |
|---|---|---|
| Ítem enviado a comanda | Dispara `VENTA_CONSUMO_RECETA` | **No dispara nada** — no hay receta ni inventario que consumir. El evento sigue siendo el que transiciona `order_items.estado`, solo pierde su efecto colateral de inventario. |
| Cancelar antes de preparación | Revierte el consumo | No hay nada que revertir — se cancela el ítem, se guarda el motivo, punto. |
| Cancelar después de preparación (merma/devolver) | Movimiento `MERMA` o `AJUSTE_POSITIVO` | Se captura el motivo (`cancellation_reason_id`) igual, **sin generar ningún movimiento real**. El dato queda listo para cuando exista Inventario — no hay que rediseñar `order_items` cuando eso pase. |

Esto significa que la UX de cancelación que diseñamos en el Módulo 01
(`04_MODULE_01_SPEC.md §4.1` — el modal con las 4 opciones y los botones
"Cancelar y registrar merma" / "Cancelar y devolver insumos") **puede
simplificarse a un solo flujo: seleccionar motivo, confirmar, cancelar**.
Los dos botones diferenciados solo tienen sentido cuando hay inventario real
detrás. Lo marco como decisión a confirmar en §14.D, no lo decido solo.

**Reglas nuevas, propias de este módulo, no existían antes:**

- Una orden se crea vacía (sin ítems) o con al menos un ítem — **a definir**
  (§14.E).
- Un `order_item` no se edita después de creado (cantidad, variante,
  modificadores) — se cancela y se crea uno nuevo. Justificación: editar un
  ítem que ya pudo haberse enviado a comanda es ambiguo (¿qué pasa si cocina
  ya lo vio?); cancelar+recrear es una operación con semántica clara en
  cualquier estado. **Propuesta, no decisión cerrada** — ver §14.F.
- El `total` de una orden se recalcula en la misma transacción que agrega,
  cancela o modifica un ítem, con bloqueo de fila sobre `orders` (aplicando
  el principio ya congelado en `02_ARCHITECTURE.md §5.2`).
- Una orden no puede cerrarse (lo que sea que "cerrar" signifique en este
  módulo, ver §14.A) si tiene ítems en estado distinto de `entregado` o
  `cancelado`.

---

## 4. Estados y transiciones

### 4.1 `orders.estado_servicio`

Ya definido en Fase 0: `abierta → en_preparacion → servida → cerrada` +
`anulada` (terminal, desde cualquier estado con las restricciones ya
existentes de `01_PRODUCT_REQUIREMENTS §4`, fila "post-cierre").

**Disparadores exactos (nuevo — no estaban definidos, es la primera vez que
se especifica):**
- `abierta`: al crear la orden.
- `en_preparacion`: cuando el primer `order_item` pasa de `nuevo` a
  `recibido` (se envió a comanda).
- `servida`: cuando **todos** los `order_items` no cancelados están en
  `entregado`.
- `cerrada`: **límite del módulo, ver §14.A** — no defino el disparador
  exacto hasta resolver el límite con Caja.

### 4.2 `order_items.estado`

Ya definido en Fase 0: `nuevo → recibido → en_preparacion → listo →
entregado`, + `cancelado` desde `nuevo` o `recibido` libremente, y desde
`en_preparacion`/`listo` con motivo (§3).

**Quién dispara cada transición (nuevo):**
- `nuevo → recibido`: acción "enviar a comanda" (garzón/POS).
- `recibido → en_preparacion → listo`: cocina (rol COCINA o quien tenga el
  permiso correspondiente, ver §6).
- `listo → entregado`: puede ser cocina (al entregar en despacho) o garzón
  (al llevarlo a la mesa) — **a definir**, depende del flujo real del
  restaurante (§14.G).

### 4.3 `tables.estado`

Ya existe en el schema desde el Módulo 01 (`libre, ocupada, reservada,
en_pago`), sin uso operativo real todavía.

**Disparadores propuestos (nuevo):**
- `libre → ocupada`: al crear una orden tipo `mesa` sobre esa mesa.
- `ocupada → en_pago`: cuando la orden asociada llega a `servida` — **o
  no**, depende otra vez del límite con Caja (§14.A).
- `→ libre`: al cerrar la orden asociada.
- `reservada`: **fuera de alcance** — no hay ningún flujo de reservas
  diseñado en ningún documento del proyecto. Si el campo existe pero nadie
  lo setea, no rompe nada; lo dejo fuera del alcance de este módulo
  explícitamente (§14.H).

---

## 5. Concurrencia

Aplica directamente el principio ya congelado en `02_ARCHITECTURE.md §5.2`
("cualquier escritura sobre un agregado compartido usa bloqueo
transaccional"), con los casos concretos que ese principio anticipaba sin
detallar:

- **Abrir una mesa:** `UPDATE tables SET estado = 'ocupada' WHERE id = ...
  AND estado = 'libre'`, condicional — si dos garzones intentan abrir la
  misma mesa desde dos teléfonos a la vez, el segundo recibe un conflicto
  explícito (409), no una sobrescritura silenciosa.
- **Agregar ítems a la misma orden desde dos dispositivos:** cada
  `order_item` es un INSERT independiente (sin conflicto entre sí), pero el
  recálculo de `orders.total` necesita `SELECT ... FOR UPDATE` sobre la fila
  de la orden dentro de la misma transacción del INSERT, para que dos
  altas simultáneas no pisen el total una a la otra (clásico *lost update*).
- **Cambiar el estado de un mismo `order_item` desde dos dispositivos**
  (poco probable pero posible: cocina y garzón tocando el mismo ítem):
  se resuelve con una transición de estado válida solo desde el estado
  actual esperado (`UPDATE ... WHERE estado = 'recibido'` al pasar a
  `en_preparacion`, por ejemplo) — el segundo intento falla con conflicto
  explícito si el estado ya cambió.
- **Doble envío del mismo pedido por reintento de red:** ya resuelto por
  `client_request_id` (idempotencia, diseñado en Fase 0, confirmado
  vigente).

---

## 6. Permisos / RBAC

**No invento códigos finales** — propongo, para que apruebes o corrijas,
siguiendo la convención real ya verificada en el Módulo 01
(`<entidad>.<accion>`, con `.view` verificado en runtime, no cosmético):

| Código propuesto | Quién lo necesita |
|---|---|
| `orders.create` | GARZÓN, CAJERO, GERENTE, ADMIN |
| `orders.view` | Todos los roles del local (incluye COCINA para ver contexto de la comanda) |
| `order_items.manage` | Agregar/cancelar ítems — GARZÓN, CAJERO, GERENTE, ADMIN |
| `order_items.update_kitchen_status` | Transicionar `recibido→en_preparacion→listo` — COCINA, GERENTE, ADMIN |
| `order_items.deliver` | Transicionar `listo→entregado` — depende de §14.G, probablemente GARZÓN + COCINA |
| `orders.close` | Depende del límite con Caja, §14.A — probablemente CAJERO, GERENTE, ADMIN |
| `orders.cancel` | Anular orden completa — GERENTE, ADMIN únicamente (acción sensible, coincide con `01_PRODUCT_REQUIREMENTS §6`) |
| `tables.operate` | Abrir/cerrar mesa (**distinto** de `tables.manage`, que ya existe y es sobre el CRUD de configuración de la mesa, no sobre su ocupación operativa) — GARZÓN, CAJERO, GERENTE, ADMIN |

Confirmar contra `03_DATABASE.md §10.2` (regla ya congelada): un
`order_item` cancelado después de preparación con motivo "insumos
recuperables" requería permiso de ajuste de inventario para decidir el
destino — **esa distinción deja de aplicar** si simplificamos el flujo de
cancelación como propuse en §3 (sin inventario real detrás, no hay decisión
de "devolver insumos" que tomar). Si mantienes el flujo completo, esa regla
de permiso sigue vigente igual.

---

## 7. Auditoría

Coherente con el principio ya establecido (acciones sensibles se auditan,
operaciones de alta frecuencia no — el historial de la propia orden ya es
su registro):

**Se audita:** cancelación de ítem (con motivo), anulación de orden completa
(con motivo), cualquier descuento aplicado manualmente (a nivel ítem o
orden), cierre forzado de una orden con ítems no entregados (si se permite,
ver §14.I).

**No se audita como evento separado** (la fila de `orders`/`order_items` y
sus timestamps ya son el registro): creación de orden, alta de ítem normal,
transición de estado de preparación en el flujo normal (nuevo→recibido→
en_preparacion→listo→entregado).

---

## 8. API necesaria (borrador, no Code-Ready)

```
POST   /api/v1/orders                          # crea orden (mesa o mostrador)
GET    /api/v1/orders                            # listado paginado, filtros por estado/local/mesa
GET    /api/v1/orders/{id}
POST   /api/v1/orders/{id}/items                 # agrega ítem (+ modificadores)
POST   /api/v1/orders/{id}/items/{item_id}/cancel
POST   /api/v1/orders/{id}/items/{item_id}/send-to-kitchen   # nuevo → recibido
PATCH  /api/v1/orders/{id}/items/{item_id}/status             # transiciones de cocina
POST   /api/v1/orders/{id}/close                 # límite con Caja, §14.A
POST   /api/v1/orders/{id}/cancel                # anulación completa
POST   /api/v1/tables/{id}/open                  # o implícito en POST /orders — §14.J
POST   /api/v1/tables/{id}/close
```

Todo endpoint de listado sigue la convención ya congelada (`limit`/`offset`,
salvo que califique para la excepción de catálogo fijo, que no aplica aquí
— `orders` va a crecer sin límite).

---

## 9. Interacción futura con KDS

`kitchen_tickets` (la proyección de solo lectura con timestamps, ya
diseñada en Fase 0) **no tiene ningún consumidor todavía** — nada la lee
porque no existe pantalla de KDS. Construirla ahora sin uso real es
trabajo especulativo, exactamente lo que este proyecto evita por principio
("no agregar funcionalidades solo porque podrían ser útiles").

**Propuesta:** este módulo construye y usa `order_items.estado` como única
fuente de verdad (ya es transaccional, ya soporta las transiciones que
necesita cocina). `kitchen_tickets` se difiere al momento de construir la
pantalla de KDS real — ahí sí tiene sentido, porque recién ahí hay un
consumidor concreto de esos timestamps. No pierde nada: `kitchen_tickets`
se puede poblar retroactivamente para órdenes futuras sin tocar el modelo
de `order_items`. **Decisión a confirmar en §14.K.**

---

## 10. Interacción futura con Inventario

Ya cubierto en el detalle de §3: `order_items.recipe_id` queda `NULL`
siempre en este módulo. Cuando exista el Módulo de Recetas, la lógica de
"al enviar a comanda, fijar la versión de receta vigente" se agrega como
un paso adicional en el mismo caso de uso que ya existe (`send-to-kitchen`),
no requiere rediseñar la tabla — el campo ya está ahí, solo vacío.

---

## 11. UX — POS de escritorio

No rediseño desde cero (tu instrucción), pero no hay ninguna pantalla de
POS definida en `05_FRONTEND_MODULE_01_SPEC.md` — ese documento es
explícitamente solo Módulo 01 (configuración/maestros). Estructura mínima
propuesta, a nivel de flujo, no de detalle pixel:

1. Selector de mesa (plano simple o lista, reutilizando `tables` del
   Módulo 01) o botón "Venta mostrador".
2. Carrito: productos → variante → modificadores (reutiliza exactamente el
   mismo modelo de selección que ya existe en la ficha de producto del
   Módulo 01, no hay que rediseñarlo).
3. Botón "Enviar a comanda" — envía los ítems `nuevo` a `recibido`.
4. Vista de cuenta/precuenta de la orden — sin acción de cobro real
   todavía (§14.A).

No se profundiza más porque el detalle real de esta UX corresponde a la
especificación Code-Ready, después de que apruebes las decisiones de esta
auditoría.

---

## 12. UX — móvil/PWA de garzón (futura, no se construye ahora)

Nada nuevo que decidir aquí — la auditoría de clientes móviles ya resolvió
lo que hacía falta (JWT sin permisos embebidos, CORS por whitelist,
`client_request_id`, PKs UUID generables por el cliente, WebSockets como
capa aditiva). El diseño de la API de este módulo (§8) ya es consistente
con esas decisiones sin ningún ajuste adicional — mismo cliente REST,
misma autenticación, mismo patrón de idempotencia.

---

## 13. Riesgos de diseño

- **El límite con Caja (§14.A) es la decisión más cara de posponer mal.**
  Si construimos "cerrar orden" ahora con una semántica que después no
  encaja con cómo funcione Caja de verdad, hay retrabajo real sobre datos
  ya en producción (órdenes cerradas de un restaurante operando).
- **Concurrencia sobre `orders.total`:** si el bloqueo transaccional no se
  implementa correctamente desde el primer incremento, es un bug que solo
  aparece bajo carga real (dos garzones simultáneos), difícil de reproducir
  en tests si no se diseñan específicamente para eso (igual que hicimos con
  el `total` de `inventory_movements` en su momento).
- **Wi-Fi inestable de restaurante:** ya mitigado a nivel de diseño
  (`client_request_id`), pero el riesgo real está en la UX — si el POS no
  comunica claramente "esto no se envió" ante un timeout, un garzón puede
  reintentar manualmente de formas que generen confusión aunque el backend
  esté protegido. Es un riesgo de UX, no de arquitectura — se resuelve en
  la especificación Code-Ready del frontend, no aquí.

---

## 14. Decisiones — TODAS CERRADAS por el Product Owner

A. **Límite con Caja: CERRADO.** Módulo 02 termina en `servida`. Nunca
   alcanza `cerrada`. Sin pagos, turnos, arqueos ni `cash_sessions`.
B. **Cancelación: CERRADO.** Motivo + confirmar + `cancelado`. Sin
   distinción de merma/devolver insumos. `cancellation_reason_id` se
   mantiene por trazabilidad y compatibilidad futura.
C. **Órdenes por mesa: CERRADO.** Una sola orden abierta por mesa. División
   de cuenta queda para el futuro Módulo de Caja.
D. **Orden vacía: CERRADO.** Se puede crear sin ítems.
E. **Edición de ítems: CERRADO.** No se editan — se cancela y se crea uno
   nuevo.
F. **Entrega: CERRADO.** `listo` = cocina terminó. `entregado` = lo llevó
   el GARZÓN (normalmente). Cocina no marca `entregado`.
G. **Numeración: CERRADO.** Correlativo legible por local y por día,
   reinicia diario, con protección transaccional. Mecanismo concreto en
   `06_MODULE_02_SPEC.md §D` (tabla `order_daily_counters`, nueva —
   necesaria para implementar esta decisión, no estaba anticipada en
   ningún documento previo).
H. **Reservas: CERRADO.** Fuera de alcance total.
I. **Cierre forzado: CERRADO.** No se desarrolla — documentado como
   decisión pendiente para el futuro Módulo de Caja.
J. **Apertura de mesa: CERRADO.** Efecto automático de la primera orden
   sobre una mesa libre, transaccional.
K. **`kitchen_tickets`: CERRADO.** Diferido hasta KDS. Consecuencia
   resuelta en `06_MODULE_02_SPEC.md`: los timestamps de preparación se
   mueven directo a `order_items` para no perder esa capacidad mientras
   `kitchen_tickets` no existe.
L. **Propinas y descuentos: CERRADO.** Ambos a nivel de orden únicamente
   (`orders.propina_total`, `orders.descuento_total`). Sin descuento por
   ítem — se elimina `order_items.descuento` del diseño original de Fase 0.

---

## 15. Propuesta de incrementos para Codex (referencial — se ajusta según tus decisiones)

1. `orders` + `order_items` + `order_item_modifiers`: modelo, migración,
   crear orden, agregar/cancelar ítem, cálculo de total con bloqueo
   transaccional, RBAC, auditoría de cancelación, tests — sin estados de
   cocina ni mesas todavía.
2. Estados de `order_items` (envío a comanda, transiciones de cocina),
   permisos de cocina, tests de concurrencia sobre transición de estado.
3. Mesas operativas: abrir/cerrar, ocupación real, concurrencia sobre
   apertura simultánea, integración con `orders`.
4. Cierre/anulación de orden, según el límite que definas en 14.A.
5. Frontend POS de escritorio: selector de mesa/mostrador, carrito, envío
   de comanda, vista de cuenta.

No incluyo KDS ni PWA de garzón como incrementos de este módulo — quedan
fuera, tal como pediste.

---

## Resumen para tu revisión

Nada de esto está autorizado para desarrollo. Antes de escribir la
especificación Code-Ready necesito tus respuestas a §14 (A hasta L) — la
más urgente es A (el límite con Caja), porque condiciona el diseño de
prácticamente todo lo demás.