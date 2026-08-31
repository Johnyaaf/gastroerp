# GastroERP — Módulo 05: Compras / Proveedores (Backend)

**Versión:** 1.2 — Incremento 1 cerrado. Agrega 2 validaciones de integridad encontradas al cerrar el Incremento 2 (estado y coherencia de la orden vinculada).
**Depende de:** `AUDITORIA_MODULO_05_COMPRAS.md` (D1-D4 cerradas),
`10_MODULE_04_SPEC.md` v1.7 (Recetas/Inventario, cerrado).
**Incremento 1 autorizado y cerrado** (`suppliers` + `purchase_orders`/
`purchase_items`, 97 tests, commit `afa119a`). Incrementos 2-3 pendientes
de autorización.

---

## A. Objetivo

Activar por primera vez `ingredient_stocks.costo_promedio_ponderado`
(hoy siempre 0) y darle una entrada real al stock — hasta ahora solo
salía por consumo (Módulo 04), nunca entraba por ningún flujo real.

## B. Alcance

`suppliers`, `purchase_orders`/`purchase_items` (con estados),
`purchases`/`purchase_receipt_items` (recepción, con o sin orden previa),
devolución a proveedor (`DEVOLUCION_COMPRA`, ya reservado desde el
Módulo 01). Recalculo real de CPP.

## C. Fuera de alcance

Integración con proveedores externos (EDI/API), cotizaciones
multi-proveedor, sugerencia automática de compra por stock mínimo,
cualquier contabilidad más allá de registrar el pasivo como dato (ya
decidido desde `01_PRODUCT_REQUIREMENTS.md §8`, no se reabre).

---

## D. Entidades y modelo de datos

### `suppliers`
Company-scoped. `id UUID PK`, `company_id FK`, `nombre`, `rut` (mismo
validador de dígito verificador módulo 11 ya usado para `companies`),
`condiciones_pago`, `activo`.

### `purchase_orders`
**Location-scoped** (D2, mismo criterio que `ingredient_stocks` — una
orden recibe en el stock de un local específico). `id UUID PK`,
`company_id FK`, `location_id FK`, `supplier_id FK`, `usuario_id FK`,
`estado` (`borrador, enviada, recibida_parcial, recibida_completa,
cancelada` — exactamente estos 5, sin agregar ninguno más), `fecha`,
`created_at`, `updated_at`.

### `purchase_items`
`id UUID PK`, `purchase_order_id FK`, `ingredient_id FK`,
`cantidad_pedida`, `costo_unitario_estimado`.

### `purchases` (recepción real)
`id UUID PK`, `purchase_order_id FK NULLABLE` (D3: recepción sin orden
previa permitida — compra spot), `company_id FK`, `location_id FK`,
`supplier_id FK`, `usuario_id FK`, `fecha`, `numero_documento`.

### `purchase_receipt_items`
`id UUID PK`, `purchase_id FK`, `ingredient_id FK`, `cantidad_recibida`,
`costo_unitario_real`, `cantidad_devuelta NUMERIC DEFAULT 0` (D1,
acumula devoluciones sobre esta línea recibida).

### Cambio a tabla existente
`inventory_movements.purchase_receipt_item_id`: se agrega el
`ForeignKeyConstraint` real (ya existía como columna reservada desde el
Módulo 01, sin FK hasta ahora).

---

## E. Estados y transiciones

### `purchase_orders.estado`
```
borrador → enviada → recibida_parcial → recibida_completa
   ↓            ↓
cancelada   cancelada
```
- `borrador`: editable (agregar/quitar `purchase_items`). Al crear.
- `enviada`: acción explícita, ya no se editan los ítems (se puede
  cancelar, no modificar).
- `recibida_parcial`/`recibida_completa`: **automático**, disparado al
  registrar una `purchases` con `purchase_order_id` apuntando a esta
  orden — compara `SUM(cantidad_recibida)` por ingrediente contra
  `cantidad_pedida`; si todos los ítems están cubiertos,
  `recibida_completa`; si al menos uno tiene algo recibido pero no todos
  completos, `recibida_parcial`.
- `cancelada`: solo desde `borrador` o `enviada` — **no** desde
  `recibida_parcial`/`recibida_completa` (ya hay stock real de por
  medio, cancelar ahí no tiene sentido de negocio; una recepción
  incorrecta se corrige con devolución, D1, no cancelando la orden).

---

## F. Reglas de negocio

1. **Recepción activa el stock y el CPP (por primera vez en todo el
   sistema):** por cada `purchase_receipt_item`, genera
   `inventory_movements` tipo `COMPRA`, incrementa
   `ingredient_stocks.stock_actual` del local correspondiente (creando
   la fila en 0 si no existía, mismo patrón ya usado en consumo), y
   recalcula `costo_promedio_ponderado`:
   ```
   nuevo_cpp = (stock_anterior × cpp_anterior + cantidad_recibida × costo_unitario_real)
               / (stock_anterior + cantidad_recibida)
   ```
   Todo bajo `SELECT FOR UPDATE` sobre `ingredient_stocks` — mismo
   patrón de concurrencia ya corregido tras bugs reales en Módulos 02/03.
2. **Recepción sin orden previa (D3):** `purchases.purchase_order_id`
   puede ser `NULL` — compra informal/spot, mismo efecto de inventario
   que una recepción con orden.
3. **Devolución a proveedor (D1):** genera `inventory_movements` tipo
   `DEVOLUCION_COMPRA`, referenciando `purchase_receipt_item_id`,
   decrementando `stock_actual` (nunca negativo por devolución — no se
   puede devolver más de lo recibido neto, validado contra
   `cantidad_recibida - cantidad_devuelta` ya acumulada). El CPP **no**
   se recalcula al devolver (el costo ya quedó promediado al recibir; una
   devolución no deshace un promedio, sería incorrecto contablemente) —
   solo se ajusta `stock_actual`.
4. **Motivo de devolución:** campo de texto libre (`motivo`), **no** el
   catálogo de `cancellation_reasons` — esos motivos son específicos de
   cancelación de venta ("insumos usados", "error de preparación"), no
   aplican a una devolución a proveedor ("llegó dañado", "no es lo
   pedido"). Se propone texto libre para el MVP en vez de crear un
   catálogo nuevo de baja frecuencia de uso — si en el futuro se necesita
   reportar por motivo de devolución, se agrega un catálogo dedicado
   entonces, no ahora.
5. **Costeo:** confirma y activa por primera vez la decisión ya cerrada
   desde Fase 0 (CPP) — no se reabre.
6. **Movimientos insert-only** — principio ya establecido en todo el
   sistema, sin excepción acá tampoco.
7. **Cuentas por pagar:** se registra como dato (`purchases` +
   `numero_documento`), sin libro contable — decisión ya cerrada desde
   `01_PRODUCT_REQUIREMENTS.md §8`, no se reabre.

---

## G. Permisos (7 códigos)

| Código | Acción |
|---|---|
| `suppliers.view`/`.manage` | Proveedores |
| `purchase_orders.view`/`.manage` | Órdenes de compra (crear, enviar, cancelar) |
| `purchases.view`/`.manage` | Recepción de compras |
| `purchases.return` | Devolución a proveedor — permiso separado, acción sensible (revierte stock ya recibido) |

**Preset (D4, cerrado):** ADMIN y GERENTE los 7. BODEGA los 7 (dueño
operativo natural del ciclo de compra, mismo criterio que Inventario).
CAJERO, GARZÓN, COCINA: **ninguno**, ni siquiera `.view` — sin caso de
uso operativo real para ellos, mismo default restrictivo ya aplicado a
`inventory.view` en el Módulo 04.

---

## H. API

```
GET/POST   /api/v1/suppliers                          (suppliers.view/.manage)
PATCH      /api/v1/suppliers/{id}
POST       /api/v1/suppliers/{id}/activate|deactivate

GET/POST   /api/v1/purchase-orders                    (purchase_orders.view/.manage)
GET        /api/v1/purchase-orders/{id}
PATCH      /api/v1/purchase-orders/{id}                # solo en borrador
POST       /api/v1/purchase-orders/{id}/send            # borrador → enviada
POST       /api/v1/purchase-orders/{id}/cancel           # solo desde borrador/enviada

GET/POST   /api/v1/purchases                          (purchases.view/.manage)
GET        /api/v1/purchases/{id}
POST       /api/v1/purchases/{id}/receipt-items/{item_id}/return   (purchases.return)
```

---

## I. Auditoría

Se audita: cancelación de orden de compra, devolución a proveedor
(acción sensible, revierte stock real). No se audita como evento
separado la recepción normal (el propio `inventory_movements` tipo
`COMPRA` ya es su registro).

---

## J. Validaciones y casos límite

- Editar `purchase_items` de una orden que no está en `borrador` →
  rechazado.
- Cancelar una orden `recibida_parcial`/`recibida_completa` → rechazado
  (E, ya cerrado).
- Devolver más cantidad de la disponible neta
  (`cantidad_recibida - cantidad_devuelta`) → rechazado (422).
- Recepción sin `purchase_order_id` → válida (D3).
- **Nuevas — gaps reales encontrados al cerrar el Incremento 2, no
  estaban explícitas aquí aunque se desprenden directo del diseño de
  `§E`:**
  - Recepción con `purchase_order_id` apuntando a una orden en
    `borrador`, `cancelada` o `recibida_completa` → rechazado (422). Solo
    se puede recibir contra una orden `enviada` o `recibida_parcial` —
    recibir contra un `borrador` no tiene sentido (nunca se le pidió al
    proveedor), y una orden `cancelada`/ya `recibida_completa` no debería
    aceptar más recepciones vinculadas.
  - Recepción cuyo `location_id`/`supplier_id` no coincide con los de la
    `purchase_order` enlazada → rechazado (422). El vínculo pierde
    sentido si el local o el proveedor no son los mismos que los de la
    orden original.

---

## K. Estrategia de tests

Mismo estándar riguroso de los 4 módulos anteriores: dominio (cálculo de
CPP con distintos escenarios de stock previo), aplicación contra
PostgreSQL real (transición automática de estado por recepción parcial
vs. completa, devolución no recalcula CPP), API, permisos (los 7
códigos, incluida la ausencia total para CAJERO/GARZÓN/COCINA), y
**concurrencia obligatoria**: dos recepciones simultáneas del mismo
ingrediente (verificar que ni el stock ni el CPP se pierden bajo
carrera), mismo patrón que ya expuso bugs reales en Módulos 02/03.

---

## L. Datos semilla

Ninguno nuevo más allá de agregar los 7 permisos al catálogo global (con
sincronización a ADMIN de empresas existentes, regla ya establecida).

---

## M. Incrementos propuestos para Codex

1. `suppliers` (CRUD estándar) + `purchase_orders`/`purchase_items`
   (CRUD + estados `borrador`/`enviada`/`cancelada` — sin recepción
   todavía). ✅ Cerrado (commit `afa119a`, 97 tests).
2. `purchases`/`purchase_receipt_items`: recepción real (con y sin
   orden previa), activación de `COMPRA` + recálculo de CPP, transición
   automática a `recibida_parcial`/`recibida_completa`. ✅ Cerrado
   (commit `c82e521`, 39 tests, incluida concurrencia real de 8
   recepciones simultáneas).
3. Devolución a proveedor (`DEVOLUCION_COMPRA`, permiso `purchases.return`,
   validación de cantidad neta disponible).
4. Frontend — documento aparte, mismo patrón que los módulos anteriores.

---

## N. Confirmación

**CODE-READY: SÍ.** D1-D4 cerradas, sin decisiones de negocio pendientes.
Único punto propuesto con criterio propio (no una decisión D1-D4
explícita): motivo de devolución como texto libre en vez de catálogo
nuevo (§F.4) — confirmalo o ajustalo al aprobar, es de bajo impacto y
fácil de cambiar si lo preferís de otra forma.