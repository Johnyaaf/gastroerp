# GastroERP — Módulo 02: Ventas / POS / Órdenes / Comandas (Backend)

**Versión:** 1.5 — FINAL, backend completo. Documenta la cascada de cancelación de items al anular orden (implementada en Incremento 3, retro-documentada aquí)
**Depende de:** `AUDITORIA_MODULO_02.md` (cerrada, decisiones A-L aprobadas),
`01_PRODUCT_REQUIREMENTS.md`, `02_ARCHITECTURE.md`, `03_DATABASE.md`,
`04_MODULE_01_SPEC.md` (patrón de estándar a replicar).
**Estado:** Especificación de **backend**. El frontend de este módulo
(POS de escritorio) se especifica aparte, después de validar el backend
contra PostgreSQL real — mismo patrón que `04` → `05` en el Módulo 01.
**CODE-READY: SÍ.** Lista para autorización formal.

---

## A. Objetivo

Permitir que GastroERP pase de sistema de configuración a sistema
operativo: crear una orden (mesa o mostrador), agregar productos con
variantes/modificadores, enviarlos a comanda, gestionar su preparación
hasta la entrega, y dejar la orden lista para cobro — sin cobrar todavía
(eso es el futuro Módulo de Caja).

## B. Alcance

- `orders`, `order_items`, `order_item_modifiers`, `order_daily_counters`
  (nueva, mecanismo de correlativo).
- Activación real de `tables.estado` (existe desde Módulo 01, sin uso
  operativo hasta ahora).
- Estados y transiciones de orden e ítem, con concurrencia protegida.
- RBAC de las 6 acciones nuevas de este módulo.
- Auditoría de cancelaciones.
- API REST completa del módulo.

## C. Fuera de alcance (explícito, ninguno se construye en este módulo)

- Cobro, pagos, turnos de caja, arqueo, `cash_sessions`, `payments`,
  `payment_reconciliations` — Módulo de Caja.
- `kitchen_tickets` y cualquier pantalla de KDS — diferido hasta ese
  módulo, sin proyección construida mientras tanto.
- Consumo real de inventario / recetas — `order_items.recipe_id` existe en
  el schema pero queda `NULL` siempre en este módulo.
- Reservas de mesa (`tables.estado = reservada`) — sin lógica alguna.
- Cierre forzado de una orden con ítems pendientes — no existe la vía
  hasta que exista Caja (queda documentado como decisión pendiente para
  ese módulo: si permite cerrar así, debe exigir motivo).
- División de cuenta / múltiples órdenes simultáneas por mesa.
- Descuentos o promociones a nivel de ítem — solo a nivel de orden.
- Venta por delivery más allá de `tipo = mostrador` sin mesa asociada (sin
  dirección, sin asignación de repartidor — no especificado, no se
  construye).
- PWA de garzón, KDS, integración con apps externas — arquitectura ya
  preparada (auditoría de clientes móviles), no se construye nada de esto
  ahora.

---

## D. Entidades y modelo de datos

### `orders`

- `id UUID PK`
- `company_id FK`, `location_id FK` (aislamiento ya establecido, sin
  cambios de patrón)
- `table_id FK NULLABLE` (nulo si `tipo = mostrador`)
- `tipo` (`mesa`, `mostrador`)
- `numero_diario INT NOT NULL` — correlativo legible, ver mecanismo abajo.
- `client_request_id UUID UNIQUE` — idempotencia, ya establecida en Fase 0.
- `estado_servicio` (`abierta, en_preparacion, servida, anulada, cerrada`)
  — **`cerrada` existe en el enum por compatibilidad futura con el Módulo
  de Caja, pero ningún caso de uso de este módulo la produce nunca.**
  Incluirla ahora evita una migración de tipo enum cuando Caja se
  construya.
- `usuario_id FK` (quien creó la orden)
- `total NUMERIC` (recalculado transaccionalmente, nunca confiado al
  cliente)
- `descuento_total NUMERIC DEFAULT 0`, `propina_total NUMERIC DEFAULT 0`
  (decisión L: únicos campos de descuento/propina de todo el módulo)
- `cancellation_reason_id FK NULLABLE`, `cancelacion_detalle TEXT NULLABLE`
  — **corrección de consistencia respecto al diseño de Fase 0:** el diseño
  original tenía `motivo_anulacion` como texto libre; se reemplaza por el
  mismo catálogo controlado que ya usa `order_items`, por la misma razón
  por la que existe ese catálogo (reportabilidad, no texto libre disperso).
- `anulada_en`, `anulada_por FK NULLABLE`
- `created_at`, `updated_at`

### `order_items`

- `id UUID PK`, `order_id FK`
- `product_id FK`, `product_variant_id FK NULLABLE`
- `client_request_id UUID UNIQUE`
- `cantidad NUMERIC`, `precio_unitario NUMERIC` (copiado al crear, nunca
  recalculado desde `products` — precio histórico fijo)
- `estado` (`nuevo, recibido, en_preparacion, listo, entregado, cancelado`)
- `recipe_id FK NULLABLE` — **siempre `NULL` en este módulo** (decisión de
  la auditoría §10, sin Inventario/Recetas todavía).
- `cancellation_reason_id FK NULLABLE`, `cancelacion_detalle TEXT NULLABLE`
- `comentario TEXT NULLABLE` (para cocina)
- `enviado_a_cocina_en`, `en_preparacion_en`, `listo_en`, `entregado_en`,
  `cancelado_en` — **nuevos, no estaban en el diseño de Fase 0.**
  Consecuencia directa de diferir `kitchen_tickets` (decisión K): esos
  timestamps iban a vivir en esa tabla; se mueven aquí para no perder la
  capacidad de medir tiempos reales de preparación, que sigue siendo un
  requisito de `01_PRODUCT_REQUIREMENTS.md §5.4`.
- `created_at`, `updated_at`

**Eliminado respecto al diseño de Fase 0:** `order_items.descuento` — no se
construye (decisión L).

### `order_item_modifiers`

**Corregido — gap real encontrado al cerrar el Incremento 1, no estaba en
el diseño original de Fase 0 ni en la versión anterior de este spec:**

- `id UUID PK`, `order_item_id FK`, `modifier_id FK`
- `precio_adicional NUMERIC` — **nuevo.** Se copia de
  `modifiers.precio_adicional` al momento de agregar el modificador, nunca
  se recalcula desde el catálogo vigente. Es el mismo principio de precio
  histórico fijo que ya aplicaba a `order_items.precio_unitario` (§F.4) —
  se me había pasado extenderlo aquí. Sin esto, cambiar el precio de un
  modificador alteraría el total de órdenes ya cerradas.

**Regla de negocio nueva (§F, omitida en la versión anterior de este
spec):** al agregar un modificador a un ítem, se valida que ese
`modifier_id` esté realmente asociado al `product_id` del ítem vía
`product_modifiers` (a través de su `modifier_group_id`) — no basta con
que el modificador exista y sea de la misma empresa. Sin esta validación,
nada impide agregar un modificador de un producto completamente distinto.

### `order_daily_counters` (nueva — mecanismo para la decisión G)

No es una decisión de negocio nueva, es el mecanismo técnico necesario
para implementar el correlativo diario ya aprobado. Sin esta tabla, no hay
forma segura de generar `orders.numero_diario` bajo concurrencia sin
condiciones de carrera.

- `location_id FK`, `fecha DATE`, `ultimo_numero INT NOT NULL DEFAULT 0`
- `PRIMARY KEY (location_id, fecha)`

**Mecanismo de asignación (obligatorio, no opcional):** dentro de la misma
transacción que crea la orden, un `UPSERT` atómico:

```sql
INSERT INTO order_daily_counters (location_id, fecha, ultimo_numero)
VALUES (:location_id, CURRENT_DATE, 1)
ON CONFLICT (location_id, fecha)
DO UPDATE SET ultimo_numero = order_daily_counters.ultimo_numero + 1
RETURNING ultimo_numero;
```

Esto es atómico a nivel de PostgreSQL sin necesidad de `SELECT ... FOR
UPDATE` explícito — el propio `ON CONFLICT DO UPDATE` serializa los
incrementos concurrentes. El valor devuelto es `orders.numero_diario`.

### `tables` (existente, Módulo 01 — sin cambios de schema)

Se activa el uso real de `estado` (`libre, ocupada, reservada, en_pago`):
- `reservada`: fuera de alcance, ningún caso de uso la toca.
- `en_pago`: **tampoco la toca este módulo** — corrección respecto al
  diseño especulativo de Fase 0, que la ligaba a `servida`. Como este
  módulo nunca cobra, una mesa servida sigue `ocupada` (los comensales
  siguen ahí, terminaron de comer, falta pagar) — `en_pago` queda
  reservado para cuando el futuro Módulo de Caja empiece a procesar el
  cobro.
- `libre → ocupada`: al crear la primera orden `tipo = mesa` sobre una
  mesa libre (decisión J), transaccional: `UPDATE tables SET estado =
  'ocupada' WHERE id = :table_id AND estado = 'libre'` en la misma
  transacción que el `INSERT` de la orden — si no afecta ninguna fila
  (la mesa ya estaba ocupada), la creación de la orden falla con conflicto
  explícito (409), no se crea una segunda orden sobre la misma mesa
  (decisión C).
- `ocupada → libre`: único camino en este módulo es la **anulación
  completa de la orden** (§F) — si la orden se anula, la mesa se libera en
  la misma transacción. No hay otro camino porque este módulo no llega a
  `cerrada`.

---

## E. Estados y transiciones

### `orders.estado_servicio`

```
abierta → en_preparacion → servida
   ↓ (desde cualquiera de los tres)
anulada
```

- `abierta`: al crear la orden (con o sin ítems, decisión D).
- `en_preparacion`: automático, cuando el primer `order_item` pasa de
  `nuevo` a `recibido`.
- `servida`: **corregido — gap real encontrado al cerrar el Incremento 2
  (cancelar el último ítem pendiente no disparaba el recálculo).**
  Condición exacta: **al menos un `order_item` en `entregado` Y ningún
  `order_item` en estado no terminal** (`nuevo/recibido/en_preparacion/
  listo`). El requisito de "al menos un entregado" es nuevo — sin él, una
  orden completamente vaciada por cancelaciones pasaría a `servida` de
  forma vacía (cero ítems no cancelados cumple "todos están entregado"
  trivialmente), lo cual no tiene sentido de negocio: nada se sirvió.
  **Disparador (corregido — decisión del Product Owner, agregar ítem a una
  orden `servida` está permitido):** el recálculo se ejecuta después de
  **cualquier** operación que pueda cambiar el resultado — envío a comanda,
  transición de cocina, entrega, cancelación, **y también agregar un ítem
  nuevo** — genéricamente, desde el mismo punto único ya construido para
  las primeras cuatro, no como una lista de casos especiales que se puede
  volver a olvidar un camino. Mismo bloqueo transaccional ya establecido
  para `total`.
  **Consecuencia explícita:** `servida` no es un estado final feliz que
  solo se abandona por anulación — si se agrega un ítem nuevo a una orden
  `servida` (ej. el cliente pide postre después de que ya le sirvieron
  todo), la orden **vuelve a `en_preparacion`** automáticamente, porque
  ahora existe un ítem en estado no terminal. Es el comportamiento
  esperado de un restaurante real.
  Si una orden queda con todos sus ítems cancelados, no pasa a `servida`
  — permanece donde estaba, esperando un ítem nuevo o la anulación
  completa de la orden (Incremento 3).
- `anulada`: acción explícita (§F), terminal, libera la mesa si aplica.
- `cerrada`: **nunca se produce en este módulo** (existe en el enum, ver §D).

### `order_items.estado`

```
nuevo → recibido → en_preparacion → listo → entregado
  ↓         ↓            ↓            ↓
cancelado (con motivo — permiso según el estado de origen, ver §G/§O)
```

- `nuevo → recibido`: acción "enviar a comanda". Dispara
  `orders.estado_servicio → en_preparacion` si es el primer ítem de la
  orden en llegar aquí.
- `recibido → en_preparacion → listo`: acción de cocina.
- `listo → entregado`: acción de garzón/cajero/gerente/admin (decisión F,
  nunca cocina). Dispara el recálculo de `orders.estado_servicio` descrito
  arriba.
- `→ cancelado`: **cancelación escalonada por estado y permiso (decisión
  cerrada en §O):**
  - Desde `nuevo`/`recibido`: GARZÓN/CAJERO y superiores, motivo +
    confirmar (decisión B).
  - Desde `en_preparacion`/`listo`: **solo** GERENTE/ADMIN, motivo
    obligatorio, siempre auditado (`order_items.cancel_in_progress`, §G).
  - Desde `entregado`: **no permitido en este módulo**, sin excepción —
    corresponde al futuro Módulo de Caja/Anulación de venta.
  - COCINA no cancela en ningún estado.
  - Las filas canceladas nunca se eliminan físicamente (ya era el diseño;
    reafirmado explícitamente por la decisión de §O).

---

## F. Reglas de negocio

1. **Concurrencia sobre agregados compartidos** (aplica el principio ya
   congelado en `02_ARCHITECTURE.md §5.2`, con los casos concretos de este
   módulo):
   - Apertura de mesa: `UPDATE ... WHERE estado = 'libre'` condicional
     (§D).
   - Recálculo de `orders.total`: `SELECT ... FOR UPDATE` sobre la fila de
     la orden, dentro de la misma transacción que agrega, cancela, o
     transiciona un ítem.
   - Transición de estado de un `order_item`: `UPDATE ... WHERE estado =
     :estado_esperado` condicional — un segundo intento sobre un ítem ya
     transicionado por otro dispositivo falla con conflicto explícito
     (409), nunca sobrescribe silenciosamente.
   - Correlativo diario: resuelto por el `UPSERT` atómico de §D, sin
     bloqueo explícito adicional.
2. **Idempotencia:** `client_request_id` único en `orders` y `order_items`
   — un reintento de red devuelve el recurso ya creado, nunca duplica
   (mecanismo ya establecido en Fase 0, sin cambios).
3. **Edición de ítems (decisión E):** un `order_item` nunca se actualiza en
   cantidad, variante o modificadores tras crearse. Cambiarlo implica
   cancelar el original (con motivo) y crear uno nuevo.
4. **Precio histórico fijo:** `order_items.precio_unitario` se copia al
   crear el ítem, nunca se recalcula desde `products.precio_venta` — un
   cambio de precio del catálogo no afecta órdenes en curso ni pasadas
   (mismo principio ya aplicado en el Módulo 01 para ventas).
5. **Cancelación de orden completa:** acción separada de cancelar un ítem
   individual. Requiere motivo (mismo catálogo `cancellation_reasons`),
   libera la mesa si `tipo = mesa`, permiso restringido (§G) por ser una
   acción sensible. **Cierre de una laguna real de esta especificación,
   nunca escrita hasta ahora:** todo `order_item` que quede en estado no
   terminal (`nuevo/recibido/en_preparacion/listo`) al momento de anular
   la orden se cancela **en cascada, con el mismo `cancellation_reason_id`
   de la orden** — no queda ningún ítem huérfano en un estado que ya no
   tiene sentido porque su orden dejó de existir operativamente. Esta
   regla se implementó y testeó (Incremento 3) antes de quedar escrita
   aquí — decidida por diálogo directo con el Product Owner durante la
   construcción, ahora retro-documentada para que no vuelva a perderse.
   Los ítems ya `entregado` no se tocan — conservan su estado real, la
   orden que los contenía simplemente queda `anulada` con historial
   parcialmente servido.
6. **Aislamiento por empresa y por local:** sin cambios respecto al patrón
   ya establecido — toda query filtra por `company_id` del JWT (404 en
   cross-tenant) y por `user_locations` cuando el recurso tiene
   `location_id` (404 en cross-local, salvo ADMIN).
7. **Inventario/Recetas no se tocan:** ningún caso de uso de este módulo
   escribe en `inventory_movements` ni resuelve `recipe_id` — permanece
   `NULL`. No es una omisión, es la decisión de la auditoría §3/§10.

---

## G. Permisos (RBAC)

7 códigos nuevos (**corregido: eran 6, la decisión de §O agrega uno más**),
siguiendo la convención ya verificada en el Módulo 01 (`.view` sí se
verifica en runtime, no es cosmético):

| Código | Acción |
|---|---|
| `orders.create` | Crear una orden (mesa o mostrador) |
| `orders.view` | Ver órdenes de la empresa/local |
| `orders.cancel` | Anular una orden completa |
| `order_items.manage` | Agregar ítems, y cancelarlos **solo desde `nuevo`/`recibido`** (decisión de §O) |
| `order_items.update_kitchen_status` | Transicionar `recibido→en_preparacion→listo` |
| `order_items.deliver` | Transicionar `listo→entregado` |
| `order_items.cancel_in_progress` | **Nuevo (§O).** Cancelar un ítem desde `en_preparacion` o `listo` — exclusivo de GERENTE/ADMIN, motivo siempre obligatorio, siempre auditado. Cancelar desde `entregado` no tiene permiso posible: no existe ninguna vía en este módulo, con o sin permiso. |

**Preset por rol** (mismo criterio de siembra ya establecido —
`02_ARCHITECTURE.md §3` sincroniza automáticamente los permisos nuevos a
ADMIN de cada empresa existente):

| Rol | Permisos |
|---|---|
| ADMIN | Los 7 |
| GERENTE | Los 7 |
| CAJERO | `orders.create, orders.view, order_items.manage, order_items.deliver` (sin `orders.cancel`, sin `update_kitchen_status`, **sin `cancel_in_progress`**) |
| GARZÓN | `orders.create, orders.view, order_items.manage, order_items.deliver` (idéntico a CAJERO, **sin `cancel_in_progress`**) |
| COCINA | `orders.view, order_items.update_kitchen_status` únicamente — sin `manage`, sin `deliver`, sin `cancel_in_progress` (decisión F + reafirmado en §O: cocina no cancela en ningún estado) |
| BODEGA | Ninguno — sin rol en este módulo |

`orders.cancel` y `order_items.cancel_in_progress` quedan ambos
restringidos a GERENTE/ADMIN — coherente con el tratamiento ya dado a
"anular venta" en `01_PRODUCT_REQUIREMENTS.md §6` (acción sensible,
siempre auditada).

Autorización por local: igual que el patrón ya establecido —
`orders`/`tables` tienen `location_id`, se valida contra `user_locations`
del usuario, ADMIN sin restricción.

---

## H. API

```
POST   /api/v1/orders                                   # crea orden (vacía o no)
GET    /api/v1/orders                                     # paginado, filtros: estado, local, mesa, fecha
GET    /api/v1/orders/{id}
POST   /api/v1/orders/{id}/items                           # agrega ítem + modificadores
POST   /api/v1/orders/{id}/items/{item_id}/send-to-kitchen  # nuevo → recibido
PATCH  /api/v1/orders/{id}/items/{item_id}/kitchen-status    # recibido→en_preparacion→listo
POST   /api/v1/orders/{id}/items/{item_id}/deliver            # listo → entregado
POST   /api/v1/orders/{id}/items/{item_id}/cancel
POST   /api/v1/orders/{id}/cancel                            # anula orden completa
```

Sin endpoint de "abrir mesa" (decisión J — efecto de `POST /orders`), sin
endpoint de cierre (fuera de alcance, §C). `GET /orders` sigue la
convención de paginación ya congelada (no califica para la excepción de
catálogo fijo — las órdenes crecen sin límite).

---

## I. Auditoría

Se audita (acción sensible, con motivo, valor anterior/nuevo cuando
aplique): cancelación de ítem, cancelación de orden completa.

No se audita como evento separado (el historial de la propia orden y sus
timestamps ya es el registro): creación de orden, alta de ítem, envío a
comanda, transiciones normales de preparación y entrega.

Igual que siempre: nunca se audita ningún dato sensible (no aplica aquí
directamente, pero se mantiene la disciplina).

---

## J. Validaciones y casos límite

- Crear una orden `tipo = mesa` sin `table_id` → rechazado.
- Crear una orden `tipo = mostrador` con `table_id` → rechazado (o se
  ignora el campo — a definir en implementación, no es una decisión de
  negocio, es un detalle de validación).
- Crear una segunda orden sobre una mesa ya `ocupada` → conflicto 409, no
  200 silencioso.
- Agregar un ítem a una orden `anulada` o inexistente/de otra empresa →
  rechazado (422/404 según corresponda).
- Transicionar un `order_item` a un estado no adyacente (ej. `nuevo` →
  `listo` directo) → rechazado.
- Cancelar un `order_item` ya `entregado` → **siempre rechazado, sin
  excepción ni permiso posible** — no existe ninguna vía en este módulo
  (decisión de §O).
- Cancelar un `order_item` en `en_preparacion`/`listo` sin
  `order_items.cancel_in_progress` (ej. un GARZÓN o CAJERO intentándolo) →
  rechazado con 403.
- Cancelar un `order_item` en `en_preparacion`/`listo` sin motivo → 422 —
  el motivo es obligatorio sin excepción en este tramo (decisión de §O).
- `GET /orders/{id}` de otra empresa/local sin autorización → 404.

---

## K. Criterios de aceptación (ejemplos representativos, no exhaustivo)

```
DADO un local con una mesa libre
CUANDO un GARZÓN con permiso crea una orden tipo mesa sobre ella
ENTONCES la orden queda ABIERTA, la mesa queda OCUPADA, y la orden tiene
  un numero_diario asignado correlativo para ese local y esa fecha.

DADO dos requests simultáneos creando una orden sobre la MISMA mesa libre
CUANDO ambos llegan al mismo tiempo
ENTONCES exactamente uno tiene éxito y el otro recibe 409.

DADO diez requests simultáneos creando órdenes en el mismo local el mismo día
CUANDO se resuelven todas
ENTONCES los diez numero_diario asignados son únicos y consecutivos, sin huecos ni duplicados.

DADO un order_item en estado LISTO
CUANDO un usuario con rol COCINA intenta marcarlo ENTREGADO
ENTONCES el sistema rechaza la operación (COCINA no tiene order_items.deliver).

DADO una orden con todos sus ítems ENTREGADOS
CUANDO el último ítem transiciona a ENTREGADO
ENTONCES orders.estado_servicio pasa automáticamente a SERVIDA.

DADO una orden tipo mesa en cualquier estado no terminal
CUANDO un GERENTE la anula con motivo
ENTONCES la orden queda ANULADA, la mesa vuelve a LIBRE, y queda auditado.

DADO un CAJERO
CUANDO intenta anular una orden completa
ENTONCES el sistema rechaza la operación (orders.cancel es GERENTE/ADMIN).

DADO un order_item en estado NUEVO
CUANDO un GARZÓN lo cancela con motivo
ENTONCES la cancelación se acepta (order_items.manage cubre este tramo).

DADO un order_item en estado EN_PREPARACION
CUANDO un GARZÓN intenta cancelarlo
ENTONCES el sistema rechaza la operación con 403
  (falta order_items.cancel_in_progress).

DADO un order_item en estado LISTO
CUANDO un GERENTE lo cancela con motivo
ENTONCES la cancelación se acepta, queda auditada, y el ítem conserva su
  fila con estado CANCELADO y su cancellation_reason_id — nunca se borra.

DADO un order_item en estado ENTREGADO
CUANDO cualquier usuario, incluido ADMIN, intenta cancelarlo
ENTONCES el sistema rechaza la operación — no existe ninguna vía en este
  módulo, independiente del permiso que tenga.

DADO un usuario con rol COCINA
CUANDO intenta cancelar un order_item en cualquier estado
ENTONCES el sistema rechaza la operación — COCINA no tiene ningún permiso
  de cancelación.

DADO una orden con dos ítems, uno ya ENTREGADO y otro NUEVO
CUANDO se cancela el ítem NUEVO (el único no entregado que quedaba)
ENTONCES orders.estado_servicio pasa automáticamente a SERVIDA — el
  recálculo se dispara por la cancelación, no solo por una entrega.

DADO una orden con un solo ítem, en cualquier estado no terminal
CUANDO ese ítem se cancela (quedando la orden sin ningún ítem entregado)
ENTONCES orders.estado_servicio NO pasa a SERVIDA — permanece en su
  estado anterior, porque no hay ningún ítem entregado.

DADO una orden en estado SERVIDA
CUANDO se agrega un ítem nuevo (decisión del Product Owner: permitido)
ENTONCES orders.estado_servicio vuelve automáticamente a EN_PREPARACION.
```

---

## L. Estrategia de tests (obligatoria, mismo estándar que Módulo 01)

- **Dominio:** validez de transiciones de estado (matriz completa de
  transiciones permitidas/rechazadas para `orders` y `order_items`).
- **Aplicación:** casos de uso completos con infraestructura mockeada —
  caso feliz + violaciones de cada regla de §F. **Nota de verificación
  pendiente (ver resumen de esta ronda):** `02_ARCHITECTURE.md §4` sí dice
  literalmente "infraestructura mockeada" para esta capa — no hay
  contradicción de documentos. Lo que hay que confirmar es si la práctica
  real del Módulo 01 alguna vez usó mocks aquí, o si en la práctica
  siempre se corrió contra PostgreSQL real en las tres capas — si es lo
  segundo, es `02_ARCHITECTURE.md` el que quedó desactualizado respecto a
  cómo se construyó todo hasta ahora, no este spec.
- **API:** contrato HTTP de cada endpoint de §H, incluidos los casos 4xx
  de §J.
- **Permisos:** por cada uno de los 7 códigos de §G, un test positivo y
  uno negativo — especialmente COCINA sin `deliver` ni ningún permiso de
  cancelación, CAJERO/GARZÓN sin `orders.cancel` ni
  `order_items.cancel_in_progress`, y GERENTE/ADMIN cancelando
  correctamente desde `en_preparacion`/`listo`. Test explícito: cancelar
  desde `entregado` se rechaza para **todos** los roles, incluido ADMIN —
  no es una cuestión de permiso, es una transición inexistente en este
  módulo.
- **Concurrencia (obligatorio, no opcional dado que son reglas nuevas de
  este módulo):** apertura simultánea de la misma mesa (un éxito, un
  conflicto), asignación del correlativo bajo concurrencia real (disparar
  N creaciones simultáneas contra PostgreSQL real, confirmar unicidad),
  transición simultánea del mismo `order_item` desde dos requests.
- **Aislamiento multi-tenant y por local:** mismo patrón ya establecido —
  orden de otra empresa/local → 404.
- **Idempotencia:** reintento con el mismo `client_request_id` no duplica
  ni la orden ni el ítem.

---

## M. Datos semilla

Ninguno nuevo más allá de agregar los 7 permisos de §G al catálogo global
existente (con la regla de sincronización a ADMIN ya establecida). No se
crean filas de negocio — `orders`/`tables` ocupadas son datos operativos
reales, no seed.

---

## N. Incrementos propuestos para Codex

1. **`orders` + `order_items` + `order_item_modifiers` +
   `order_daily_counters`:** modelo, migración, crear orden (vacía o no,
   con correlativo y apertura de mesa transaccional), agregar ítem,
   cancelar ítem **solo en el tramo `nuevo`/`recibido`** (motivo
   simplificado, permiso `order_items.manage`), cálculo de total con
   bloqueo, los 4 permisos que aplican a este incremento
   (`orders.create`, `orders.view`, `order_items.manage`, y el catálogo
   de permisos con los 7 códigos ya sembrados aunque algunos no se usen
   todavía), auditoría de cancelación de ítem, tests — incluyendo los de
   concurrencia de correlativo y de apertura de mesa. Sin transiciones de
   cocina todavía.
2. **Transiciones de `order_items`** (envío a comanda, estados de cocina
   vía `order_items.update_kitchen_status`, entrega vía
   `order_items.deliver`), recálculo automático de
   `orders.estado_servicio`, **y la cancelación escalonada desde
   `en_preparacion`/`listo` vía `order_items.cancel_in_progress`** — va
   en este incremento y no en el 1, porque esos estados recién existen
   acá. Tests de concurrencia de transición de estado, y los tests de
   permisos específicos de la cancelación escalonada (§L).
3. **Anulación completa de orden** (motivo, liberación de mesa, permiso
   restringido `orders.cancel`, auditoría), tests.
4. **Frontend POS de escritorio** — se especifica en un documento aparte
   después de validar los 3 incrementos de backend contra PostgreSQL real,
   mismo patrón que `04` → `05` en el Módulo 01.

---

## O. Decisión de la sección anterior — CERRADA

**Cancelación de `order_items` escalonada por estado y por permiso,**
decisión final del Product Owner:

- Desde `nuevo`/`recibido` ("pendiente" — el ítem todavía no empezó a
  prepararse): cancelación permitida para GARZÓN/CAJERO y superiores, con
  el flujo simplificado ya establecido en la decisión B (motivo +
  confirmar).
- Desde `en_preparacion` o `listo`: cancelación permitida **solo** para
  GERENTE/ADMIN, con motivo obligatorio (sin excepción) y auditoría —
  cubierto por el permiso nuevo `order_items.cancel_in_progress` (ver §G).
- Desde `entregado`: **no se permite cancelar en este módulo, bajo ninguna
  condición ni permiso.** Cualquier reversión de un ítem ya entregado
  corresponde al futuro Módulo de Caja/Anulación de venta — no se
  construye ninguna vía de escape aquí.
- COCINA no tiene permiso de cancelar en ningún estado (ya establecido en
  §G, reafirmado aquí sin cambios).
- Los ítems cancelados **nunca se eliminan físicamente** — ya era el
  comportamiento por diseño (`estado = cancelado`, fila conservada con su
  `cancellation_reason_id`), reafirmado explícitamente por esta decisión,
  sin cambio de implementación necesario.

**CODE-READY: SÍ.** No queda ninguna decisión de negocio pendiente para
este módulo.