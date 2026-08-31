# GastroERP — Módulo 05: Frontend de Compras / Proveedores (Especificación)

**Versión:** 1.1 — CODE-READY. Corrige un resumen previo incorrecto sobre
3 contratos (progreso de orden, resolución de nombres, herencia de
local/proveedor) con evidencia real de código.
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

**Nuevo, necesario — confirmado, no opcional (§M):** `IngredientLookup`
(mapa id→nombre de ingredientes) y `SupplierLookup` (mapa id→nombre de
proveedores, construido igual a partir de `GET /suppliers`) — ninguna
respuesta de este módulo resuelve nombres, confirmado con evidencia real
de código. Nombres de local se resuelven con `LocationContext` ya
existente.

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
- **Seguimiento pedido vs. recibido — CORREGIDO con evidencia real de
  código (§M), revierte una confirmación anterior que resultó
  incorrecta:** `GET /purchase-orders/{id}` **NO** trae cantidades
  recibidas por ítem — `PurchaseItemResponse` solo expone
  `cantidad_pedida`/`costo_unitario_estimado`. El frontend **debe
  calcular el progreso cruzando `GET /purchases?purchase_order_id=X`**,
  sumando `cantidad_recibida` de los `purchase_receipt_items` de cada
  recepción vinculada, agrupado por `ingredient_id`, para mostrar
  "Pedido: 20kg — Recibido: 12kg — Pendiente: 8kg". No es opcional: sin
  este cálculo, la pantalla de detalle de orden no cumple su propósito.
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
  **no debería ocurrir nunca desde la UI**, porque el formulario
  autocompleta esos dos campos del lado del cliente al elegir la orden
  (§E, confirmado que el backend NO los hereda solo — el frontend es
  quien debe copiarlos y bloquearlos como solo lectura mientras haya una
  orden seleccionada).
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

## M. Verificación técnica — CERRADA con evidencia real de código
(archivo + línea), que corrige un resumen previo equivocado

**1. `GET /purchase-orders/{id}` NO trae progreso de recepción.**
`PurchaseItemResponse` solo expone `cantidad_pedida`/
`costo_unitario_estimado` — ningún campo de cantidad recibida acumulada.
El cálculo existe internamente (`_recalculate_purchase_order_state`)
pero solo decide el `estado` agregado de la orden, nunca se expone por
ítem. **El frontend debe calcular el progreso por ingrediente cruzando
`GET /purchases?purchase_order_id=X` y sumando `cantidad_recibida` de
`purchase_receipt_items` agrupado por `ingredient_id`** — era la
alternativa "más compleja" que dejé anotada en F.2, ahora confirmada
como la única vía real.

**2. Ninguna respuesta de este módulo resuelve nombres — ni ingrediente,
ni proveedor, ni local.** `PurchaseReceiptItemResponse`/`PurchaseResponse`
exponen `ingredient_id`/`supplier_id`/`location_id` crudos, sin ningún
`JOIN` de serialización. El frontend necesita **tres mapas de
resolución**, no solo el `IngredientLookup` ya previsto: también
`SupplierLookup` (nuevo, construido igual que `IngredientLookup` a
partir de `GET /suppliers`) y reutilizar `LocationContext` ya existente
para nombres de local.

**3. `location_id`/`supplier_id` son obligatorios en el body de
`POST /purchases` SIEMPRE — nunca se heredan automáticamente, ni
siquiera con `purchase_order_id` presente.** El backend solo valida que
coincidan con los de la orden vinculada (rechaza si no coinciden), pero
exige que el cliente los mande explícitos en cada request. **El
formulario de "Recibir" (F.2/F.3), al elegir una orden, debe
autocompletar estos dos campos del lado del cliente** (tomándolos de los
datos ya cargados de esa orden) y dejarlos de solo lectura mientras haya
una orden seleccionada — el usuario nunca debería poder escribir un
valor que sabe que va a fallar, aunque técnicamente el campo exista en
el body.

**CODE-READY: SÍ**, con estas tres correcciones ya incorporadas al
documento (ver F.2/F.3/E actualizados abajo).