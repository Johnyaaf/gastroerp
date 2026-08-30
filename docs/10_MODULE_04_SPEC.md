# GastroERP — Módulo 04: Recetas / Inventario (Backend)

**Versión:** 1.7 — FINAL, backend completo (5 incrementos). Cierra
ambigüedad de `inventory.view` (CAJERO/GARZÓN/COCINA sin acceso, por
defecto, ampliable cuando exista un caso de uso real). Incremento 5:
merma automática en cascada de `cancel_order` (§E.7) +
`ingredient_id`/`location_id` propios en `InventoryMovementResponse`
(§K.6).
**Depende de:** `AUDITORIA_MODULO_04_RECETAS_INVENTARIO.md` (D1-D4 cerradas),
`06_MODULE_02_SPEC.md` v1.5, `08_MODULE_03_CAJA_SPEC.md` v1.6.
**No autoriza desarrollo todavía.**

---

## A. Objetivo y principio rector

Dar vida real a `tiene_receta`, `recipe_id` y `ingredient_id` — campos que
ya existen en el schema, preparados de antemano, siempre vacíos hasta hoy.

**Principio rector (tuyo, lo adopto tal cual):** el inventario no es una
tabla de saldos, es una secuencia auditable de movimientos que explica por
qué el stock tiene ese saldo. Ninguna funcionalidad de este módulo debe
romper esa cadena: `productos → ingredientes → unidades → recetas →
versiones → consumo → movimientos → stock por local → ajustes →
mermas/devoluciones`.

## B. Alcance

`units_of_measure`, `ingredients` (location-scoped, D3), `recipes`/
`recipe_items` (versionadas), `inventory_movements` (insert-only),
`inventory_counts`/`inventory_count_items`. Modificación real de
`send_to_kitchen` (Módulo 02) para consumo real. Reactivación de la
distinción merma/devolución al cancelar (D2). FKs reales agregadas a
`product_variants.recipe_id`, `modifiers.ingredient_id`,
`order_items.recipe_id` (hoy UUID simples sin constraint).

## C. Fuera de alcance

FIFO real (arquitectura preparada, no implementada). Transferencias entre
locales (D4 — sin tabla ni endpoint, solo se anticipan los tipos
`TRANSFER_OUT`/`TRANSFER_IN` en el enum para no requerir una migración de
tipo después). Compras/proveedores (módulo aparte, ya estaba planeado
separado desde `01_PRODUCT_REQUIREMENTS.md`).

---

## D. Entidades y modelo de datos

### `units_of_measure`
`id UUID PK`, `company_id FK`, `nombre` (`kg, g, l, ml, un`), `activo`.
Patrón CRUD estándar del Módulo 01.

### `ingredients` — **CORREGIDO, cambio de diseño real tras el Incremento 2**

**Company-scoped**, no location-scoped como se especificó originalmente
en v1.0. Describe *qué es* el ingrediente (compartido por toda la
empresa), no su stock físico:
- `id UUID PK`, `company_id FK`
- `nombre`, `unit_of_measure_id FK`, `activo`

**Por qué se corrigió:** `recipes` es de empresa (una receta no cambia
por local), pero la v1.0 tenía `ingredients` location-scoped — eso hacía
que `recipe_items.ingredient_id` solo pudiera apuntar a la fila de un
local específico, rompiendo la receta para cualquier otro local que
vendiera el mismo producto. Se separa la *definición* (empresa) del
*stock físico* (local, tabla nueva abajo).

### `ingredient_stocks` — **nueva, resuelve la corrección de arriba**

Location-scoped, lo que sí varía por local:
- `id UUID PK`, `ingredient_id FK`, `location_id FK`
- `stock_actual NUMERIC` (desnormalizado, actualizado con `SELECT FOR
  UPDATE` en la misma transacción del movimiento)
- `costo_promedio_ponderado NUMERIC`, `stock_minimo NUMERIC`
- `UNIQUE(ingredient_id, location_id)`

**Regla de creación automática:** si al consumir (Incremento 3) no existe
todavía la fila de stock para ese `ingredient_id` + `location_id`, se crea
automáticamente con `stock_actual = 0` antes de aplicar el movimiento —
coherente con la decisión ya cerrada de permitir stock negativo sin
bloquear (§O punto 2). Nadie necesita dar de alta manualmente el stock de
cada ingrediente en cada local antes de poder usarlo.

**Retro-documentado al cerrar el Incremento 3, y confirmado
explícitamente por el Product Owner en la revisión final (no queda como
default aceptado sin más — es una decisión de negocio consciente):** si
`products.tiene_receta = true` pero no existe ninguna versión de receta
vigente para ese producto, `send_to_kitchen` **rechaza con 422** en vez
de enviar a comanda sin consumir nada. Es distinto del caso de "stock
insuficiente" (§O punto 2, sí permite seguir) — acá el problema es una
configuración incompleta del producto (alguien marcó `tiene_receta=true`
sin cargar la receta), no una situación operativa del día a día. Bloquear
fuerza a corregir el dato antes de vender ese producto con receta
incompleta, en vez de dejarlo vender sin trazabilidad silenciosamente.

### `recipes`
`id UUID PK`, `product_id FK`, `version INT`, `vigente_desde`,
`vigente_hasta NULLABLE`, `rendimiento_porciones INT`. Sin cambios
respecto a Fase 0 — el versionado ya estaba bien diseñado.

### `recipe_items`
`id UUID PK`, `recipe_id FK`, `ingredient_id FK`, `cantidad`,
`unit_of_measure_id FK`, `merma_pct`, `es_opcional`, `es_descontable`.
Sin cambios respecto a Fase 0.

### `inventory_movements`
Insert-only. `id UUID PK`, `ingredient_stock_id FK` (**corregido:**
apunta a `ingredient_stocks`, no a `ingredients` directamente — de ahí sí
se deriva el `location_id` real de forma inequívoca). `tipo`: `COMPRA,
VENTA_CONSUMO_RECETA, MERMA, AJUSTE_POSITIVO, AJUSTE_NEGATIVO,
INVENTARIO_FISICO, DEVOLUCION_COMPRA, DEVOLUCION_VENTA, TRANSFER_OUT,
TRANSFER_IN` (los dos últimos, D4: reservados en el enum, sin columna de
origen ni endpoint que los use todavía — evita una migración de tipo el
día que se implementen).
Columnas de origen (FK reales, no polimórficas — mismo patrón ya
corregido en la auditoría Code-Ready del Módulo 01): `order_item_id
NULLABLE`, `purchase_receipt_item_id NULLABLE` (reservada, sin tabla de
compras todavía), `inventory_count_item_id NULLABLE`,
`cancellation_reason_id NULLABLE`, `movimiento_reversa_de_id NULLABLE`
(auto-referencia). `cantidad`, `costo_unitario`, `stock_anterior`,
`stock_posterior`, `usuario_id FK`, `observacion`.

### `inventory_counts`/`inventory_count_items`
Sin cambios respecto a Fase 0.

### Cambios a tablas existentes (agregar FK real donde ya había UUID simple)
- `product_variants.recipe_id → recipes.id` (ya existe el UUID, se agrega
  el `ForeignKeyConstraint`).
- `modifiers.ingredient_id → ingredients.id` (ídem).
- `order_items.recipe_id → recipes.id` (ídem).

---

## E. Reglas de negocio

1. **Consumo real al enviar a comanda (D1):** modificación de
   `send_to_kitchen` (`application/orders/use_cases.py:641`). Al
   transicionar `nuevo → recibido`: si `products.tiene_receta = false`,
   no hace nada (ej. bebidas embotelladas). Si es `true`: resuelve la
   receta vigente (`product_variants.recipe_id` si está seteado, si no
   `recipes` activa del `product_id`), fija `order_items.recipe_id` a esa
   versión (costo histórico fijo, mismo principio que el precio), y por
   cada `recipe_item` resuelve/crea la fila de `ingredient_stocks`
   correspondiente al `location_id` de la orden (creándola en 0 si no
   existe, §D) y genera un `inventory_movements` tipo
   `VENTA_CONSUMO_RECETA` con `cantidad = recipe_item.cantidad *
   order_item.cantidad * (1 + merma_pct)`, descontando
   `ingredient_stocks.stock_actual` bajo `SELECT FOR UPDATE`.
2. **Stock insuficiente — CERRADO (opción b):** no bloquea el envío a
   comanda. `ingredients.stock_actual` puede quedar en negativo. El
   movimiento `VENTA_CONSUMO_RECETA` se genera igual, con
   `stock_posterior` negativo si corresponde — es información real, no
   se oculta ni se trunca en cero. Queda como insumo directo para el
   reporte de varianza (categoría B) y para una futura alerta visual en
   el frontend (no especificada aquí, corresponde al documento de
   frontend).
3. **Cancelación con reversión de inventario (D2), límite de permiso
   CERRADO:** cancelar desde `nuevo` no tiene efecto de inventario (nada
   se consumió todavía) — `order_items.manage` alcanza. Cancelar desde
   `recibido` en adelante **ya implica consumo real** (el consumo ocurre
   exactamente en la transición `nuevo → recibido`), por lo tanto
   requiere `order_items.cancel_in_progress` (GERENTE/ADMIN) — **este
   permiso se amplía respecto a su alcance original del Módulo 02** (que
   cubría solo `en_preparacion`/`listo`) para incluir también `recibido`.
   El usuario con ese permiso elige explícitamente `MERMA` (no vuelve al
   stock) o **reversa** — **corregido, ambigüedad propia detectada al
   cerrar el Incremento 3:** el tipo real grabado es `AJUSTE_POSITIVO`
   con `movimiento_reversa_de_id` apuntando al consumo original, **no
   `DEVOLUCION_VENTA`** como decía ambiguamente la v1.3 (ese tipo
   describe un escenario distinto: un cliente devolviendo algo ya
   entregado, que nunca aplica en este flujo — el ítem que se cancela acá
   nunca llegó a manos del cliente). Motivo obligatorio del catálogo ya
   existente en ambos casos.
4. **Costeo:** promedio ponderado (CPP), decisión ya cerrada desde Fase
   0, no se reabre.
5. **Movimientos insert-only, nunca UPDATE/DELETE físico** — principio ya
   establecido en todo el sistema.
6. **Concurrencia:** `SELECT FOR UPDATE` sobre la fila del ingrediente en
   toda escritura de `stock_actual` — mismo patrón ya corregido para
   `orders.total`/`cash_registers` tras encontrar bugs reales de
   condición de carrera en esos módulos.
7. **Merma automática en cascada de anulación completa (gap real
   encontrado al cerrar el frontend, decisión cerrada — corrige
   `cancel_order` del Módulo 02):** `cancel_order` cascada-cancela los
   `order_items` no terminales con un `UPDATE` directo, sin pasar por la
   reversión de receta del Incremento 3 — si esos ítems ya consumieron
   inventario, el saldo quedaba descontado sin ningún movimiento que lo
   explicara, violando el principio rector de este módulo. **Corregido:**
   todo ítem cascada-cancelado por `cancel_order` que tenga `recipe_id`
   no nulo (ya consumió receta) genera automáticamente un movimiento
   `MERMA`, con motivo heredado del `cancellation_reason_id` de la orden
   — sin preguntarle a nadie ítem por ítem, porque en una anulación
   completa no hay quien decida "merma vs. devolución" uno por uno. Es
   la asunción más conservadora posible (nunca asume que el insumo se
   recuperó sin que alguien lo confirme explícitamente).

---

## F. Permisos (9 códigos — corregido, el encabezado original decía "6" por error de conteo mío)

`ingredients.view`/`.manage`, `units_of_measure.view`/`.manage`,
`recipes.view`/`.manage`, `inventory.view`, `inventory.adjust`
(GERENTE/ADMIN, acción sensible), `inventory_counts.manage`.

**Preset por rol — CERRADO (decisión confirmada directamente durante el
Incremento 1, retro-documentada aquí para que no se pierda, mismo patrón
ya aplicado en módulos anteriores):**

| Rol | Permisos |
|---|---|
| ADMIN | Los 9, automático (regla de sincronización ya establecida) |
| GERENTE | Todos los `.manage`/`.view` de este módulo, incluido `inventory.view` |
| BODEGA | Todos los `.manage`/`.view` de este módulo, incluido `inventory.view` — mismo nivel que GERENTE, coherente con que este es exactamente el rol operativo dueño del inventario |
| CAJERO, GARZÓN, COCINA | Solo `.view` de `ingredients`, `units_of_measure`, `recipes` — **`inventory.view` (stock por local + movimientos) queda explícitamente fuera para estos tres roles, ambigüedad encontrada y cerrada al construir el Incremento 4.** Ningún caso de uso real lo justifica todavía; se amplía con un cambio de una línea el día que exista uno (ej. una pantalla de POS mostrando disponibilidad real de stock a COCINA). |

`recipes.manage`, `inventory.adjust` e `inventory_counts.manage` siguen
sembrados en el catálogo pero **sin asignar a ningún rol no-ADMIN
todavía** más allá de GERENTE/BODEGA arriba — correcto, ya que sus casos
de uso reales llegan en los Incrementos 2/3, no en este.

---

## G. Auditoría

Se audita: ajuste manual de stock, conteo físico con diferencia, decisión
de merma vs. devolución al cancelar. No se audita como evento separado el
consumo automático por venta (el propio `inventory_movements` ya es su
registro).

---

## H. API (borrador)

```
GET/POST   /api/v1/units-of-measure                (units_of_measure.view/.manage)
GET/POST   /api/v1/ingredients                       (ingredients.view/.manage — solo nombre/unidad, company-scoped)
GET        /api/v1/ingredients/{id}/stocks            (ingredients.view — filas de ingredient_stocks por local)
PATCH      /api/v1/ingredients/{id}/stocks/{location_id}  (inventory.adjust — editar stock_minimo; stock_actual NUNCA editable directo, solo vía movimientos)
GET/POST   /api/v1/recipes                          (recipes.view/.manage)
PATCH      /api/v1/recipes/{id}                       # crea nueva versión, no edita la vigente
GET        /api/v1/inventory-movements               (inventory.view, filtros ingredient_id/location_id/tipo)
POST       /api/v1/inventory-movements/adjustments   (inventory.adjust)
GET/POST   /api/v1/inventory-counts                  (inventory_counts.manage)
```

---

## I. Alcance MVP (A/B/C — ya reflejado en B/C de este documento)

Sin cambios respecto a la auditoría §9 — A es lo que este documento
especifica, B (conteo físico + varianza) y C (FIFO, transferencias,
compras) quedan fuera.

---

## J. Estrategia de tests

Mismo estándar riguroso de los 3 módulos anteriores: dominio (cálculo de
CPP, cálculo de cantidad con merma), aplicación contra PostgreSQL real
(consumo real al enviar a comanda, reversión al cancelar), API, permisos,
y **concurrencia obligatoria**: dos ventas simultáneas consumiendo el
mismo ingrediente (verificar que ninguna actualización de stock se
pierde), mismo patrón de test que ya expuso bugs reales en Módulos 02/03.

---

## K. Incrementos propuestos para Codex (referencial)

1. `units_of_measure` + `ingredients` (CRUD, location-scoped). ✅ Cerrado.
2. `recipes` + `recipe_items` (CRUD, versionado) + FKs reales agregadas a
   las 3 columnas ya existentes. ✅ Cerrado.
3. Modificación de `send_to_kitchen` (consumo real, permite stock
   negativo sin bloquear) + reversión en cancelación (D2) + ampliación de
   `order_items.cancel_in_progress` para cubrir `recibido` en adelante
   (modificación puntual al RBAC ya existente del Módulo 02, con su
   propio test de regresión de permisos) — el incremento más delicado,
   toca código de Módulo 02 ya en producción. ✅ Cerrado.
4. **Nuevo — cierre de 3 gaps de API encontrados al auditar el frontend,
   estrictamente acotado, sin ampliar alcance:**
   - `GET /api/v1/ingredients/{id}/stocks`: lista paginada de
     `ingredient_stocks` de ese ingrediente (filtro opcional
     `location_id`), permiso `inventory.view` — primer caso de uso real
     de ese permiso, sembrado desde el Incremento 1 sin ningún endpoint
     hasta ahora.
   - `GET /api/v1/inventory-movements`: lista paginada (filtros
     `ingredient_id`, `location_id`, `tipo`, rango de fecha), permiso
     `inventory.view`. Solo lectura — sin ningún endpoint de escritura
     manual de movimientos (categoría B, sigue fuera de alcance).
   - `PATCH` de `recipe_id` en variante: extender el endpoint de edición
     de variante ya existente (`PATCH /products/{id}/variants/{variant_id}`,
     Módulo 01) para aceptar `recipe_id` opcional en el body — permiso
     `products.manage`, sin permiso nuevo. **Validación nueva, necesaria
     para que la regla tenga sentido:** el `recipe_id` enviado debe
     pertenecer a una receta cuyo `product_id` coincida con el producto
     de esa variante — no se puede asignar la receta de un producto
     distinto.
5. Frontend — Bloques 1-3, cerrados. ✅ Cerrado.
6. **2 correcciones finales encontradas al construir el frontend completo
   (§E.7 arriba + gap de contrato), última pasada antes de cerrar el
   módulo del todo. ✅ Cerrado (Incremento 5):**
   - `cancel_order`: merma automática en cascada para ítems ya con
     `recipe_id` (§E.7, corrección de regla de negocio).
   - `InventoryMovementResponse` agrega `ingredient_id` y `location_id`
     propios (derivados de `ingredient_stock_id`, ya resuelto
     internamente) — hoy el frontend no puede mostrar nombres sin un
     filtro activo porque la respuesta no los expone directo. Aditivo
     puro, no rompe el contrato existente.

Módulo 04 backend: **CERRADO POR COMPLETO** (Incrementos 1-5). Sin deuda
técnica pendiente más allá de las categorías B (ajustes manuales de
stock, conteo físico/`inventory_counts`) y C (FIFO real, transferencias
entre locales, compras/proveedores) ya diferidas desde el principio (§B,
§C) — nunca prometidas para este alcance.

---

## O. Confirmación — AMBOS PUNTOS CERRADOS

**Punto 1 — CERRADO.** `order_items.cancel_in_progress` se amplía para
cubrir `recibido` en adelante (antes solo `en_preparacion`/`listo`). El
límite de permiso pasa a coincidir exactamente con el límite de consumo
real de inventario: `nuevo` (sin consumo, `order_items.manage` alcanza),
`recibido` en adelante (consumo real ya ocurrido, requiere
`cancel_in_progress`, GERENTE/ADMIN).

**Punto 2 — CERRADO, opción (b).** Stock insuficiente al enviar a comanda
**no bloquea** — se permite, el stock puede quedar negativo, y queda
marcado/visible para corrección posterior (reporte de varianza,
categoría B). No se interrumpe la operación real del restaurante por un
dato de inventario potencialmente desactualizado.

**CODE-READY: SÍ.** Sin decisiones de negocio pendientes.