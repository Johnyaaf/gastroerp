# GastroERP — Módulo 06: Reportes (Backend)

**Versión:** 1.0 — CODE-READY
**Depende de:** `AUDITORIA_MODULO_06_REPORTES.md` (D1-D4 cerradas),
`10_MODULE_04_SPEC.md` v1.7, `12_MODULE_05_SPEC.md` v1.2.
**No autoriza desarrollo todavía.**

---

## A. Objetivo

Responder las preguntas de negocio de `01_PRODUCT_REQUIREMENTS.md §7`
que hoy no tienen ninguna pantalla: ventas, ticket promedio, producto
más vendido/rentable, food cost real, mermas por período. **No incluye**
varianza de inventario (D2, bloqueada sin conteo físico).

## B. Alcance

Endpoints de agregación de solo lectura sobre datos ya existentes.
**Una sola adición de schema:** `order_items.costo_receta_historico`
(snapshot, D1).

## C. Fuera de alcance

Varianza de inventario (D2 — requiere `inventory_counts`, módulo propio
futuro). Reportes de caja (ya resueltos en Módulo 03). Cualquier
exportación a PDF/Excel — no pedida, no se construye.

---

## D. Cambio de schema — snapshot de costo histórico (D1)

`order_items.costo_receta_historico NUMERIC NULLABLE` — **corrige la
misma clase de problema que ya resolvimos para el precio**
(`precio_unitario` fijo, nunca recalculado). Se fija en la misma
transacción de `send_to_kitchen` (Módulo 02/04, tercera modificación a
ese caso de uso) donde ya se generan los `inventory_movements` tipo
`VENTA_CONSUMO_RECETA` — se computa como
`SUM(cantidad × costo_unitario)` de esos mismos movimientos recién
generados para ese ítem, sin ninguna consulta adicional (el dato ya está
en memoria en esa transacción). `NULL` si el producto no tiene receta
(`tiene_receta = false`) — no se asume costo cero, se asume "sin costo
registrado" (ver nota de negocio en §F.3).

---

## E. Endpoints

```
GET /api/v1/reports/sales           (reports.view.sales)
GET /api/v1/reports/profitability   (reports.view.profitability)
GET /api/v1/reports/waste           (reports.view.inventory)
```

Filtros comunes a los tres (D3, D4): `fecha_desde`, `fecha_hasta`
(obligatorios — sin rango, ninguna agregación sobre todo el historial
sin límite), `location_id` (opcional — agregado de toda la empresa si
se omite).

### `GET /reports/sales`
- Totales del período: monto facturado (`SUM(orders.total)` sobre
  `estado_servicio IN (servida, cerrada)` — no `anulada`), cantidad de
  órdenes, ticket promedio (`AVG`).
- Desglose por producto: cantidad vendida, ingreso generado.
- Desglose por hora del día (para "¿cuánto vendí por hora?").

### `GET /reports/profitability`
- Por producto: cantidad vendida, ingreso, costo (`SUM(costo_receta_historico)`
  — `NULL` si nunca se registró ningún ítem con receta para ese
  producto en el período, no cero), margen $ y % (solo calculable donde
  hay costo).
- **Food cost % agregado del período:** `SUM(costo_receta_historico) /
  SUM(precio_unitario × cantidad)`, calculado **solo sobre los ítems que
  tienen costo registrado** — si se incluyera el ingreso de productos
  sin receta en el denominador sin su costo correspondiente, el food
  cost quedaría artificialmente bajo. Se documenta explícitamente en la
  respuesta cuánto ingreso quedó fuera del cálculo por no tener costo
  registrado, para que no sea un número engañoso sin contexto.

### `GET /reports/waste`
- `inventory_movements` tipo `MERMA` del período, agregado por
  ingrediente: cantidad total, costo estimado (`cantidad × costo_unitario`
  de cada movimiento).

---

## F. Reglas de negocio

1. **Órdenes anuladas nunca cuentan** en ningún reporte de ventas — ya
   es data anulada, no ingreso real.
2. **Costo histórico fijo, nunca recalculado** — mismo principio que el
   precio, ahora también para el costo (D1, corrige el hallazgo de la
   auditoría).
3. **Productos sin receta no tienen costo registrado, no costo cero.**
   Nota operativa para vos, no una regla del sistema: si querés
   rentabilidad real de un producto de reventa simple (ej. una bebida
   embotellada), la forma de que el sistema lo sepa es darle una receta
   trivial (1 ingrediente, cantidad 1) — el sistema ya lo soporta sin
   ningún cambio adicional, es una decisión operativa tuya, no algo que
   este módulo deba resolver de otra forma.
4. **Sin varianza de inventario** — no se construye ningún endpoint que
   la prometa (D2).

---

## G. Permisos (3 códigos)

`reports.view.sales`, `reports.view.profitability`, `reports.view.inventory`.

**Preset:** ADMIN y GERENTE los 3. BODEGA solo `reports.view.inventory`
(coherente con ser dueño operativo del inventario, sin necesidad de ver
rentabilidad financiera). CAJERO, GARZÓN, COCINA: ninguno.

---

## H. Validaciones

- Sin `fecha_desde`/`fecha_hasta` → rechazado (422) — no se permite
  agregar sobre todo el historial sin límite.
- `fecha_desde > fecha_hasta` → rechazado (422).

---

## I. Estrategia de tests

Dominio: cálculo de food cost excluyendo ingreso sin costo registrado
(caso explícito de la regla §F). Aplicación contra PostgreSQL real: con
datos reales de los 5 módulos anteriores (una venta con receta, una sin,
una orden anulada que no debe contar, una merma real). API: contrato +
422 de rango de fechas faltante. Permisos: los 3 códigos, BODEGA con
acceso parcial (solo inventory, no profitability).

---

## J. Datos semilla

Ninguno nuevo más allá de agregar los 3 permisos al catálogo global
(sincronización a ADMIN de empresas existentes, regla ya establecida).

---

## K. Incrementos propuestos para Codex

1. Migración del snapshot (`costo_receta_historico`) + modificación de
   `send_to_kitchen` para fijarlo.
2. `GET /reports/sales`.
3. `GET /reports/profitability` (incluido el food cost con la exclusión
   correcta de ingreso sin costo) + `GET /reports/waste`.
4. Frontend — documento aparte.

---

## L. Confirmación

**CODE-READY: SÍ.** D1-D4 cerradas, sin decisiones de negocio pendientes.
