# GastroERP — Auditoría del Módulo 06: Reportes

**Versión:** 0.1 — Auditoría pre-especificación. NO es Code-Ready.
**Método:** auditado contra el estado real de los 5 módulos cerrados
(01-05). A diferencia de los módulos anteriores, este no tiene diseño de
Fase 0 propio — `01_PRODUCT_REQUIREMENTS.md §7` solo listó las preguntas
de negocio a responder, sin ningún modelo de datos.

---

## 1. Qué datos reales existen para responder cada pregunta de §7

| Pregunta (`01_PRODUCT_REQUIREMENTS.md §7`) | ¿Respondible hoy? |
|---|---|
| ¿Cuánto vendí hoy/por hora/por producto? | **Sí** — `orders`/`order_items` reales, con `created_at`/`entregado_en`. |
| ¿Producto más vendido vs. más rentable? | **Sí, parcial** — "más vendido" es directo (`SUM(cantidad)`). "Más rentable" requiere el costo real de la receta al momento de la venta — `order_items.recipe_id` ya fija la versión histórica, pero el costo de esa versión no se guarda como número fijo, se recalcularía contra `recipe_items`/`ingredient_stocks.costo_promedio_ponderado` **actual**, no el de ese momento (ver hallazgo, §2). |
| ¿Costo de venta (COGS) y margen, real vs. teórico? | **Parcial, con la misma limitación de arriba.** |
| ¿Cuánto debería tener en inventario vs. cuánto tengo? (varianza) | **NO — bloqueado.** Requiere conteo físico independiente (`inventory_counts`, categoría B del Módulo 04, nunca construida) para comparar contra el stock calculado por el sistema. Sin un segundo dato real, no hay nada que comparar — el stock del sistema no puede validarse contra sí mismo. |
| ¿Cuánto desperdicié (mermas)? | **Sí** — `inventory_movements` tipo `MERMA` ya existe y es real desde el Módulo 04. |
| ¿Cuánto debería haber en caja vs. cuánto hay? | **Ya resuelto, no es parte de este módulo** — el cierre de turno (Módulo 03) ya muestra `efectivo_esperado`/`efectivo_contado`/`diferencia`. |
| ¿Ticket promedio? | **Sí** — `AVG(orders.total)` sobre órdenes cerradas. |
| ¿Food cost %? | **Parcial**, misma limitación de costo histórico que "más rentable". |

## 2. Hallazgo real: el costo de una venta pasada no queda fijado como número

`order_items.recipe_id` fija **qué versión** de receta se usó (correcto,
ya se decidió así), pero el **costo en pesos** de esa venta se calcularía
hoy recalculando `recipe_items × costo_promedio_ponderado` — y el CPP
**cambia con el tiempo** (cada compra nueva lo recalcula). Eso significa
que si generás un reporte de rentabilidad de una venta de hace un mes,
el costo que te va a mostrar es el CPP **de hoy**, no el que era real en
el momento de esa venta — el mismo problema que ya resolvimos para el
precio de venta (`order_items.precio_unitario` se copia, fijo) nunca se
resolvió para el costo de receta.

**No lo resuelvo por mi cuenta** — es una decisión real (§10, D1).

## 3. Entidades necesarias

**Ninguna tabla nueva de negocio.** Este módulo es de **solo lectura**
sobre datos ya existentes — endpoints de agregación (`GROUP BY`,
`SUM`/`AVG`/`COUNT`), no una tabla propia. La única entidad nueva
posible sería un snapshot de costo histórico (§10 D1), si se decide
construirlo.

## 4. Riesgos de performance (nuevo, no aplicaba a módulos anteriores)

Los módulos anteriores nunca necesitaron agregar sobre todo el historial
de ventas — este sí. Con el volumen de un restaurante real (cientos de
órdenes por día, no millones), consultas agregadas directas con índices
adecuados alcanzan sin necesidad de tablas de resumen pre-calculadas.
Se deja como decisión de implementación, no de negocio — no se
pre-optimiza sin evidencia de que haga falta.

## 5. Permisos (propuesta)

`reports.view.sales` (ventas, ticket promedio, producto más vendido),
`reports.view.profitability` (rentabilidad, food cost — información
financiera más sensible, separado del anterior), `reports.view.inventory`
(mermas, consumo). Propuesta de preset: GERENTE + ADMIN todos. BODEGA
solo `reports.view.inventory` (coherente con que ya es dueño operativo
del inventario). CAJERO/GARZÓN/COCINA: ninguno.

## 6. Alcance MVP (A/B/C)

**A — imprescindible:** ventas por período/producto/hora, ticket
promedio, producto más vendido, mermas por período.

**B — depende de D1:** rentabilidad y food cost con costo histórico real
(si se decide construir el snapshot).

**C — fuera de alcance, bloqueado estructuralmente:** varianza de
inventario (requiere `inventory_counts`, no existe — sería su propio
mini-módulo previo, no parte de Reportes).

## 7. Decisiones que necesito que tomes

**D1 — ¿Se agrega un snapshot de costo histórico a `order_items`?**
(ej. `costo_receta_historico`, fijado en el mismo momento que
`recipe_id`, igual que ya se hace con `precio_unitario`). Sin esto, la
rentabilidad histórica real (no la de hoy) nunca va a ser correcta.
Recomiendo **sí** — es una modificación puntual y barata a
`send_to_kitchen` (que ya está fijando `recipe_id` en esa misma
transacción), mucho más barata que intentar reconstruir el costo
histórico después sin haberlo guardado nunca.

**D2 — ¿Construimos el conteo físico (`inventory_counts`) ahora, como
prerrequisito de un futuro reporte de varianza, o directamente NO
entra en el alcance de este módulo ni del inmediatamente siguiente?**
Recomiendo dejarlo completamente fuera por ahora — es un módulo propio
en sí mismo (con su propio flujo operativo de "contar físicamente y
conciliar"), no una sub-tarea de Reportes.

**D3 — ¿Reportes por local, o agregado de toda la empresa?** Con un solo
local real hoy, no cambia nada práctico, pero define el diseño de los
filtros. Recomiendo ambos: filtro opcional por `location_id`, agregado
si no se especifica.

**D4 — ¿Rango de fechas libre, o períodos predefinidos (hoy/semana/mes)?**
Recomiendo rango libre (`fecha_desde`/`fecha_hasta`) — los predefinidos
son solo una capa de UI sobre el mismo filtro, no hace falta duplicar
lógica en el backend.

---

Con tus respuestas, preparo la especificación Code-Ready.
