# GastroERP — Auditoría del Módulo 04: Recetas / Inventario

**Versión:** 0.1 — Auditoría pre-especificación. NO es Code-Ready.
**Estado:** Para tu revisión. No autoriza desarrollo.
**Método:** auditado contra el estado real de Módulos 01-03 (backend +
frontend, todos cerrados) y contra `03_DATABASE.md §3/§7` — que es diseño
de Fase 0, nunca implementado ni auditado hasta ahora.

---

## 1. Estado real — nada de este módulo existe todavía

| Entidad propuesta en Fase 0 | Estado real |
|---|---|
| `ingredients` | No existe. Cero implementación. |
| `units_of_measure` | No existe. No hay ninguna pantalla de "unidades de medida" en el Módulo 01 real. |
| `recipes`, `recipe_items` | No existen. |
| `inventory_movements`, `inventory_counts`, `inventory_count_items` | No existen. |
| `order_items.recipe_id` | **Sí existe, real, siempre `NULL` hoy** (confirmado en el schema real de `OrderItemResponse` del Módulo 02) — es el punto de enganche ya preparado para este módulo. |
| `products.tiene_receta` | **No confirmado como campo real** — ver §8, verificación pendiente. |
| `product_variants.recipe_id` | **No confirmado como campo real** — ver §8. |
| `modifiers.ingredient_id`/`cantidad_ingrediente` | **No confirmado como campo real** — ver §8. |
| `cancellation_reasons` | Ya existe, real, compartido (Módulo 01, reutilizado por Módulos 02/03) — no es específico de Inventario a pesar de estar archivado bajo esa sección en Fase 0. |

**No asumo que ningún campo de Fase 0 relacionado con recetas existe en el
schema real más allá de `order_items.recipe_id`**, que sí está confirmado
con evidencia (el JSON real del endpoint).

---

## 2. Consecuencia directa — dos decisiones que quedaron suspendidas en
Módulo 02 y ahora hay que reabrir

### 2.1 Consumo real de inventario al enviar a comanda

`06_MODULE_02_SPEC.md §F` dice explícitamente: *"Ítem enviado a comanda: no
dispara nada — no hay receta ni inventario que consumir. El evento sigue
siendo el que transiciona `order_items.estado`, solo pierde su efecto
colateral de inventario."*

Esto significa que **`send_to_kitchen` (Módulo 02, ya en producción) necesita
una modificación real** para que este módulo tenga efecto: al transicionar
`nuevo → recibido`, además de lo que ya hace, debe (a) resolver la receta
vigente del producto/variante, (b) fijar `order_items.recipe_id` a esa
versión, y (c) generar los movimientos `VENTA_CONSUMO_RECETA` correspondientes.
No es una tabla nueva aislada — es tocar un caso de uso que ya está
funcionando en producción.

### 2.2 Cancelación con merma/devolución de insumos

`AUDITORIA_MODULO_02.md` (decisión B, cerrada en su momento): *"Cancelar
ítem = seleccionar motivo + confirmar + cambiar a cancelado. No mostrar ni
implementar las acciones diferenciadas de 'registrar merma' o 'devolver
insumos'... mientras no exista Inventario."*

Ahora que va a existir, hay dos caminos y no elijo por mi cuenta (§10):
- **(a)** Reactivar la distinción completa: al cancelar un ítem que ya
  generó consumo, el usuario elige explícitamente si el insumo se perdió
  (`MERMA`) o se recupera (`AJUSTE_POSITIVO`, reversa del consumo).
- **(b)** Dejar la cancelación como está (simple, sin esa distinción) y
  que este módulo solo trabaje sobre movimientos generados por ventas
  efectivamente entregadas, no por cancelaciones — la corrección de stock
  por cancelación se resolvería como un ajuste manual posterior, no
  automático.

---

## 3. Entidades necesarias (nuevas, ninguna existe)

- `units_of_measure`: catálogo simple (`kg, g, l, ml, un`), company-scoped,
  mismo patrón CRUD del Módulo 01.
- `ingredients`: `nombre`, `unit_of_measure_id`, `stock_actual`
  (desnormalizado, actualizado transaccionalmente — mismo principio ya
  usado para `orders.total`), `costo_promedio_ponderado`, `stock_minimo`.
  **Decisión pendiente de scoping (§10):** ¿company-scoped o
  location-scoped? Fase 0 lo diseñó company-scoped (un solo stock
  agregado), pero el resto del sistema distingue cuidadosamente qué es de
  empresa y qué es de local — con multi-local real a futuro, un ingrediente
  compartido entre locales con un solo `stock_actual` no tendría sentido
  físico (dos locales no comparten la misma heladera).
- `recipes`: versionado (`vigente_desde`/`vigente_hasta`), ya diseñado en
  Fase 0, sin cambios necesarios — coincide con el principio ya aplicado a
  precios de producto (nunca se recalcula histórico).
- `recipe_items`: cantidad, merma normal de preparación, opcional/
  descontable — sin cambios respecto a Fase 0.
- `inventory_movements`: **corrección heredada, no nueva** — ya se
  documentó en el cierre del Módulo 01 que la FK `order_items.product_variant_id`
  tiene protección real (`NO ACTION`), y que `TRANSFERENCIA` sigue sin
  columna de origen (deuda documentada desde entonces, nunca resuelta,
  ahora sí hay que decidirla porque este módulo la construye de verdad).
- `inventory_counts`/`inventory_count_items`: conteo físico periódico, sin
  cambios respecto a Fase 0.

---

## 4. Integración con Módulo 02 (obligatoria, no opcional)

- `send_to_kitchen`: modificación real (§2.1).
- Cancelación de ítem: modificación real solo si se elige la opción (a)
  de §2.2.
- **No se toca nada de Caja (Módulo 03)** — los pagos no tienen relación
  directa con inventario.

---

## 5. Reglas de negocio (heredadas de decisiones ya cerradas, no nuevas)

- Costeo: **promedio ponderado (CPP)**, ya decidido desde
  `01_PRODUCT_REQUIREMENTS.md` — no se reabre. FIFO queda como arquitectura
  preparada, no implementada.
- Precio/receta histórica: una venta ya facturada nunca cambia de costo
  porque se edite la receta después — mismo principio ya aplicado a
  `order_items.precio_unitario`.
- Movimientos insert-only, nunca UPDATE/DELETE físico — mismo principio
  de todo el sistema.
- Actualización de `ingredients.stock_actual` con bloqueo transaccional
  (`SELECT FOR UPDATE`) en la misma transacción que el movimiento — mismo
  patrón ya usado para `orders.total` y `cash_sessions`.

---

## 6. Permisos (propuesta, no cerrada)

`ingredients.view`/`.manage`, `units_of_measure.view`/`.manage`,
`recipes.view`/`.manage`, `inventory.view` (movimientos/stock),
`inventory.adjust` (ajustes manuales, acción sensible — restringido a
GERENTE/ADMIN, mismo criterio que otras acciones financieras/sensibles),
`inventory_counts.manage`. Confirmar preset por rol en la especificación
Code-Ready, no aquí.

---

## 7. Riesgos de concurrencia

Mismo principio ya establecido: dos ventas simultáneas consumiendo el
mismo ingrediente necesitan `SELECT FOR UPDATE` sobre la fila del
ingrediente antes de descontar — si no, dos descuentos concurrentes
pueden perder una actualización (el mismo tipo de bug que ya encontramos
y corregimos para `orders.total` y `cash_registers`).

---

## 8. Verificación técnica — no decisión de negocio, mandar a Codex

1. ¿`products` tiene hoy algún campo real equivalente a `tiene_receta`, o
   solo existe `requiere_preparacion` (que es sobre ruteo a cocina, no
   sobre inventario)?
2. ¿`product_variants` tiene ya una columna `recipe_id` en el schema real,
   o hay que agregarla en este módulo?
3. ¿`modifiers` tiene ya `ingredient_id`/`cantidad_ingrediente`, o hay que
   agregarlos?
4. Confirmar el nombre y firma exactos del caso de uso `send_to_kitchen`
   en el código real, para saber exactamente dónde se engancha el consumo.

---

## 9. Alcance MVP propuesto (A/B/C)

**A — imprescindible:** `units_of_measure`, `ingredients` (CRUD + stock),
`recipes`/`recipe_items` (CRUD, versionado), consumo real al enviar a
comanda (§2.1), costeo CPP, tab "Receta" del Módulo 01 activado.

**B — necesario para un módulo funcional:** conteo físico
(`inventory_counts`), ajustes manuales de stock, reporte de varianza
teórico vs. real (el reporte diferenciador que identificamos desde la
Fase 0).

**C — futuro:** FIFO real, `TRANSFERENCIA` entre locales con su propia
entidad, compras/proveedores (módulo aparte, ya estaba planeado como
"Módulo de Compras" separado desde el inicio).

---

## 10. Decisiones que necesito que tomes

**D1 — Consumo real al enviar a comanda (§2.1):** ¿confirmas que se
reactiva y se modifica `send_to_kitchen`? Sin esto, este módulo no tiene
ningún efecto real sobre las ventas.

**D2 — Cancelación con merma/devolución (§2.2):** ¿opción (a) reactivar la
distinción completa, o (b) dejar la cancelación simple y resolver stock de
cancelaciones aparte?

**D3 — Scoping de `ingredients`:** ¿company-scoped (un stock agregado,
como lo diseñó Fase 0) o location-scoped (stock físico separado por
local, coherente con que dos locales no comparten heladera)? Recomiendo
location-scoped, aunque hoy solo exista un local real — evita una
migración de modelo el día que exista el segundo.

**D4 — `TRANSFERENCIA` entre locales:** ¿se resuelve en este módulo (se
necesitaría una tabla `location_transfers`, deuda documentada desde el
Módulo 01) o queda fuera del alcance (categoría C)? Recomiendo dejarla
fuera — nadie la pidió explícitamente y depende de que exista más de un
local real operando.

---

Con tus respuestas a D1-D4 y la verificación técnica de §8, preparo la
especificación Code-Ready — mismo proceso que los tres módulos anteriores.
