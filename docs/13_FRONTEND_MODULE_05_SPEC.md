# GastroERP — Módulo 05: Frontend de Compras / Proveedores (Especificación)

**Versión:** 1.0 — CASI CODE-READY, con puntos VERIFICAR explícitos
**Depende de:** `12_MODULE_05_SPEC.md` v1.2 (backend, cerrado, 3
incrementos), `05_FRONTEND_MODULE_01_SPEC.md` / `11_FRONTEND_MODULE_04_SPEC.md`
(reutilización de infraestructura administrativa).
**Nota de método:** por indicación tuya, sin auditoría separada. Los
contratos usados salen de los informes reales de entrega de los 3
incrementos del backend. Donde el detalle exacto no fue reportado, queda
marcado **VERIFICAR**, no asumido.

---

## A. Objetivo

Dar interfaz real al ciclo de compras: proveedores, órdenes de compra
con seguimiento de recepción, recepciones (con y sin orden previa), y
devoluciones — todo lo que hoy solo existe por API.

## B. Alcance

Pantallas de Proveedores, Órdenes de Compra (con seguimiento pedido vs.
recibido), Recepciones (con devolución por línea).

## C. Fuera de alcance

Todo lo que el backend mismo dejó fuera (§C de `12_MODULE_05_SPEC.md`):
integración con proveedores externos, cotizaciones, sugerencia
automática de compra, contabilidad más allá del dato.

---

## D. Decisión de navegación (sin necesidad de tu confirmación — mismo
precedente ya usado en Módulo 04)

Compras vive en el **panel administrativo**, no dentro del modo POS —
mismo criterio ya aplicado a Ingredientes/Recetas/Movimientos del Módulo
04: es una operación de trastienda (BODEGA/GERENTE/ADMIN), no de punto
de venta. Tres ítems de navegación nuevos: **Proveedores**, **Órdenes de
Compra**, **Recepciones**.

---

## E. Reutilización (confirmado, sin rediseño)

`DataTable`+`Drawer`+`ConfirmDialog`+`Toast` (patrón CRUD estándar),
`PermissionGuard`, cliente API con paginación ya establecida. Para
Órdenes de Compra y Recepciones (entidades con líneas/ítems, más
complejas que un CRUD simple): mismo patrón de página completa con tabs
o secciones ya usado para `RecetasPage`/`ProductoFormPage`, no un
`Drawer` angosto — no entran cómodas ahí.

**Nuevo, necesario:** `IngredientLookup` (mapa id→nombre de
ingredientes, mismo rol que `CatalogContext` cumple para productos en el
modo POS) — **VERIFICAR:** confirmar que `purchases`/`purchase_receipt_items`
no traen el nombre del ingrediente resuelto (mismo patrón de no
desnormalización ya confirmado en todos los módulos anteriores, pero no
verificado puntualmente para estas dos tablas).

---

## F. Pantallas

### F.1 Proveedores
Patrón CRUD estándar, sin variaciones: `nombre`, `rut` (validado con el
mismo dígito verificador ya usado en el resto del sistema),
`condiciones_pago`, activar/desactivar.

### F.2 Órdenes de Compra
- **Lista:** proveedor, local, estado (badge de 5 colores:
  `borrador` gris, `enviada` azul, `recibida_parcial` ámbar,
  `recibida_completa` verde, `cancelada` rojo/tachado), fecha.
- **Detalle/formulario:** proveedor, local, lista de `purchase_items`
  (ingrediente, cantidad pedida, costo unitario estimado) — editable
  solo mientras `estado = borrador`. Botones "Enviar" (`borrador →
  enviada`) y "Cancelar" (solo desde `borrador`/`enviada`).
- **Seguimiento pedido vs. recibido, VERIFICAR:** no tengo confirmado si
  `GET /purchase-orders/{id}` devuelve, por cada `purchase_item`, la
  cantidad ya recibida acumulada (necesario para mostrar "Pedido: 20kg —
  Recibido: 12kg — Pendiente: 8kg"). Si no viene en la respuesta, el
  frontend tendría que calcularlo cruzando contra
  `GET /purchases?purchase_order_id=X` y sumando `cantidad_recibida` por
  ingrediente — funcionalmente posible, pero hay que confirmar cuál de
  los dos caminos corresponde antes de programar.
- Desde una orden `enviada`/`recibida_parcial`: botón **"Recibir"** que
  navega a Recepciones (F.3) con la orden pre-seleccionada.

### F.3 Recepciones (Purchases)
- **Lista:** proveedor, local, fecha, número de documento, orden de
  compra vinculada (o "Sin orden" si `purchase_order_id` es null — D3,
  ya confirmado).
- **Crear:** con o sin orden de compra previa. Si se elige una orden,
  pre-cargar sus `purchase_items` pendientes como sugerencia de líneas a
  recibir (editable — la cantidad recibida real no tiene que coincidir
  exacto con lo pedido). Sin orden: alta libre de líneas
  (ingrediente + cantidad + costo real).
- **Detalle:** lista de `purchase_receipt_items` con `cantidad_recibida`,
  `costo_unitario_real`, `cantidad_devuelta` acumulada. Por cada línea
  con saldo neto disponible (`cantidad_recibida - cantidad_devuelta >
  0`): acción **"Devolver"** — modal con cantidad + motivo (texto libre,
  no catálogo — ya confirmado en `§F.4` del backend).

---

## G. Estados — representación visual

`purchase_orders.estado`: 5 valores, badges distintos (§F.2). Sin
transición manual a `recibida_parcial`/`recibida_completa` — el frontend
solo refleja lo que el backend calcula automáticamente al recibir.

---

## H. Errores y concurrencia

Mismo esquema ya establecido en todo el sistema (`{"detail": "..."}`,
mostrado directo). Casos nuevos:
- 422 al recibir contra una orden en estado no válido (`borrador`,
  `cancelada`, `recibida_completa`) — mostrar el mensaje real, no dejar
  que la UI ofrezca esa orden como opción si ya se sabe que va a fallar
  (filtrar el selector de "orden a recibir" a solo `enviada`/
  `recibida_parcial`, mismo criterio que ya aplicamos al selector de
  receta por variante en el Módulo 04).
- 422 al recibir con local/proveedor distinto al de la orden vinculada —
  no debería ocurrir desde la UI si el formulario hereda esos campos de
  la orden elegida (no editables en ese caso), pero confirmar ese
  comportamiento al implementar.
- 422 al devolver más de lo disponible neto — mostrar el saldo
  disponible real, no dejar que el usuario adivine cuánto puede devolver.
- Ninguna operación de este módulo es optimista (dinero e inventario
  real, mismo principio que Caja e Inventario).

---

## I. Mapeo Frontend → API

| Acción | Endpoint | Permiso |
|---|---|---|
| CRUD proveedores | `/suppliers` | `suppliers.view/.manage` |
| CRUD orden de compra | `/purchase-orders` | `purchase_orders.view/.manage` |
| Enviar orden | `POST /purchase-orders/{id}/send` | `purchase_orders.manage` |
| Cancelar orden | `POST /purchase-orders/{id}/cancel` | `purchase_orders.manage` |
| Registrar recepción | `POST /purchases` | `purchases.manage` |
| Ver recepciones | `GET /purchases` | `purchases.view` |
| Devolver línea | `POST /purchases/{id}/receipt-items/{item_id}/return` | `purchases.return` |

---

## J. Performance

Sin polling — operaciones síncronas, mismo criterio que Caja e
Inventario. Catálogo de ingredientes cacheado (reutilizando el mismo
mecanismo ya construido en Módulo 04).

---

## K. Criterios de aceptación (representativos)

```
DADO una orden de compra en estado BORRADOR
CUANDO se intenta seleccionarla en el flujo de "Recibir"
ENTONCES no aparece como opción — solo enviada/recibida_parcial son
  seleccionables.

DADO una recepción con una línea de 10kg recibidos y 3kg ya devueltos
CUANDO se intenta devolver 8kg más
ENTONCES el sistema rechaza (422) y muestra el saldo real disponible (7kg).

DADO una orden de compra ENVIADA
CUANDO se registra una recepción que cubre todas sus líneas
ENTONCES el badge de la orden pasa a RECIBIDA_COMPLETA, reflejando lo
  que calculó el backend, sin cálculo propio en frontend.
```

---

## L. Estrategia de tests

Mismo estándar riguroso de los módulos anteriores: CRUD estándar,
permisos exhaustivos (ausencia total para CAJERO/GARZÓN/COCINA, presente
para BODEGA/GERENTE/ADMIN), selector de orden filtrado a estados
válidos, flujo de devolución con validación de saldo.

---

## M. Verificación técnica pendiente (antes de Code-Ready total)

1. ¿`GET /purchase-orders/{id}` incluye cantidades recibidas acumuladas
   por ítem, o hay que calcularlas cruzando con `GET /purchases`?
2. ¿`purchase_receipt_items`/`purchase_items` traen nombre de
   ingrediente resuelto, o solo `ingredient_id` (patrón esperado, no
   confirmado puntualmente)?
3. Al crear una recepción con `purchase_order_id`, ¿el body acepta/
   requiere `location_id`/`supplier_id` explícitos, o los hereda
   automáticamente de la orden (evitando que el frontend pueda mandar
   algo inconsistente)?

**CODE-READY: casi.** Estos 3 puntos son de verificación rápida, no
decisiones de negocio — un solo prompt de verificación a Codex los
cierra, mismo patrón ya usado en el Módulo 03.
