# GastroERP — Módulo 02: Frontend POS (Especificación)

**Versión:** 1.1 — FINAL, frontend completo (3 bloques). Cocina incluye variante/modificadores (aprobado retro), filtro de Cocina cerrado con invariante demostrada
**Depende de:** `06_MODULE_02_SPEC.md` v1.5 (backend, cerrado),
`AUDITORIA_FRONTEND_MODULO_02.md` v0.2 (decisiones D1-D4 cerradas, 7
contratos verificados con evidencia real), `05_FRONTEND_MODULE_01_SPEC.md`
(reutilización de infraestructura).
**Estado:** CODE-READY. Sin contratos sin verificar, sin decisiones de
negocio pendientes.

---

## A. Objetivo

Dar al Módulo 02 (backend, ya cerrado) una interfaz operable: mesas,
armado de pedido, envío a cocina, vista de cocina mínima, entrega, y
anulación — todo dentro de los límites ya definidos (sin cobro, sin KDS
completo, sin inventario).

## B. Alcance

Vista de Mesas, Detalle de Orden (catálogo + panel de pedido), Vista de
Cocina mínima (decisión D1). Reutiliza `AuthContext`, `LocationContext`,
cliente API, `PermissionGuard`, componentes base del Módulo 01.

## C. Fuera de alcance (explícito)

Cobro/cierre (Módulo de Caja), KDS completo (estaciones, tiempos,
alertas — solo transiciones básicas), división de cuenta, reservas,
inventario/recetas, PWA de garzón como app separada (esta especificación
es responsive, no una PWA instalable aparte), edición de ítems ya creados
(se cancela y se recrea, decisión ya cerrada).

---

## D. Arquitectura de navegación

El POS es un **modo de trabajo separado** del panel administrativo del
Módulo 01, no una pantalla más del mismo sidebar — la velocidad de
operación que requiere (§2 de la auditoría) es incompatible con la
densidad de un panel de configuración. Un ítem "POS" en el sidebar actual
(visible solo si el usuario tiene `orders.create` o `orders.view`) lleva a
un layout propio de pantalla completa, sin el sidebar administrativo.
Dentro del modo POS: Vista de Mesas (entrada), Detalle de Orden, Vista de
Cocina (ítem de navegación propio dentro del modo POS, visible solo con
`order_items.update_kitchen_status`).

---

## E. Pantallas

### E.1 Vista de Mesas

- **Objetivo:** punto de entrada del POS — ver ocupación y abrir órdenes.
- **Datos:** `GET /tables` (Módulo 01) + `GET /orders?location_id=X&estado=abierta` y con `estado=en_preparacion`, `estado=servida` (tres llamadas combinadas, o una por cada estado activo — decisión de implementación, no de negocio) para correlacionar mesa↔orden (D4, resuelto en frontend).
- **Layout:** grilla de tiles por mesa — número, zona, badge de estado
  (`libre` verde, `ocupada` ámbar con `numero_diario` de su orden activa,
  `en_pago`/`reservada` sin uso en este módulo pero se muestran si
  aparecen). Tile fijo "Venta mostrador".
- **Acciones:** tocar mesa `libre` → `POST /orders` (`tipo: mesa,
  location_id, table_id, client_request_id`) → navega al detalle.
  Tocar mesa `ocupada` → navega directo a la orden ya correlacionada.
  Tocar "Venta mostrador" → `POST /orders` (`tipo: mostrador,
  location_id, client_request_id`, sin `table_id`).
- **Polling:** 5-8s (D3), pausado mientras el usuario está en otra
  pantalla del POS.
- **Error 409** (mesa ya ocupada por otro dispositivo justo antes del
  tap): mostrar el `detail` real del backend ("La mesa ya está ocupada")
  y refrescar la grilla — no reintentar automáticamente.
- **Permisos:** requiere `orders.create` para abrir, `orders.view` para
  solo ver.

### E.2 Detalle de Orden

- **Objetivo:** armar y gestionar el pedido de una orden abierta.
- **Datos:** `GET /orders/{id}` (trae `items[]` anidados con
  `modifiers[]`, confirmado — una sola llamada). Enriquecido en cliente
  cruzando `product_id`/`product_variant_id`/`modifier_id` contra el
  catálogo ya cacheado del Módulo 01 (el backend no desnormaliza nombres,
  confirmado — ver nota de la auditoría §15).
- **Layout:** dos zonas (catálogo + panel de orden), según §G (responsive).
- **Zona catálogo:** categorías (tabs/chips) + grid de productos
  disponibles + buscador (reutiliza patrón del Módulo 01). Tocar producto
  → si tiene variantes/modificadores, mini-selector inline (no una
  página completa como en el Módulo 01 — acá es un paso rápido dentro de
  un flujo de venta, no edición de catálogo); si no, agrega directo.
- **Zona panel de orden:** lista de `items[]` — nombre resuelto,
  cantidad, variante, modificadores, `comentario`, precio, badge de
  estado (§F), botón cancelar por ítem (habilitado según estado + permiso,
  §I). Total, botón **"Enviar a cocina"** (solo visible si hay ítems en
  `nuevo`, decisión D2), botón **"Anular orden"** (solo `orders.cancel`).
- **Envío a cocina (D2):** el usuario revisa el panel, toca un único
  botón. El frontend dispara `POST .../send-to-kitchen` por cada ítem
  `nuevo` visible (no hay endpoint batch, confirmado — G1 de la
  auditoría). Maneja fallos parciales explícitamente: si 3 de 4 tienen
  éxito, refresca la orden desde backend (`GET /orders/{id}`) y muestra
  claramente cuál falló y por qué (`detail` del error), sin reintentar
  solo ni fingir que todo salió bien.
- **Polling:** 3-4s (D3) mientras la pantalla está abierta, más refetch
  inmediato tras cada mutación propia.
- **Agregar ítem a orden `servida`:** permitido (decisión ya cerrada en
  el backend), la orden vuelve a `en_preparacion` — el frontend solo
  refleja el nuevo `estado_servicio` que devuelve el backend, no lo
  calcula.

### E.3 Vista de Cocina (mínima, decisión D1)

- **Objetivo:** operar las transiciones de preparación ya construidas en
  backend, sin ningún elemento de un futuro KDS (sin estaciones, sin
  tiempos, sin alertas).
- **Datos:** `GET /orders?location_id=X&estado=en_preparacion` **(cerrado
  al construir el Bloque 3, con invariante demostrada, no solo probado):**
  todo `order_item` en `recibido`/`en_preparacion` pertenece siempre a una
  orden con `estado_servicio = en_preparacion` — consecuencia directa de
  cómo el backend recalcula ese estado (§E de este documento). Una sola
  llamada alcanza, no hace falta combinar `estado=abierta`. El detalle de
  cada orden (`items[]`) se obtiene con `GET /orders/{id}` por cada orden
  encontrada — sin endpoint bulk, es N+1 por ciclo de polling, mismo
  límite ya aceptado para `CatalogLookup` (§O).
- **Layout:** lista simple de ítems en `recibido`/`en_preparacion`,
  agrupados por orden (número de orden + mesa/mostrador), con nombre
  resuelto (mismo cruce cliente que E.2), cantidad, comentario. **Ampliado
  al cerrar el Bloque 3 (aprobado, retro-documentado):** también muestra
  variante y modificadores resueltos vía `CatalogLookup` — el texto
  original de esta sección solo pedía "nombre, cantidad, comentario", pero
  una vista de cocina sin esa información es operacionalmente inútil
  (cocina necesita saber "sin cebolla" o el tamaño para preparar bien). No
  es una funcionalidad nueva, es dato ya disponible en la misma fuente que
  ya se consulta — se aprueba porque cumple la vara de "necesario para que
  la vista mínima sea real", no la de "podría ser útil". Botón grande por
  ítem: "Iniciar preparación" (`recibido → en_preparacion`) o "Marcar
  listo" (`en_preparacion → listo`) según su estado actual —
  `PATCH .../kitchen-status`.
- **No incluye:** entrega (`listo → entregado` es acción del garzón, E.2
  o una acción rápida ahí, no de esta vista — decisión F del Módulo 02,
  cocina nunca entrega).
- **Polling:** mismo criterio que una orden abierta, 3-4s.
- **Permisos:** requiere `order_items.update_kitchen_status`.

---

## F. Estados — representación visual

`order_items.estado`: `nuevo` (gris), `recibido` (azul), `en_preparacion`
(ámbar), `listo` (verde), `entregado` (verde oscuro/check), `cancelado`
(rojo, tachado). `StatusBadge` del Módulo 01 se extiende con este set —
es un dominio de valores distinto al que ya maneja (activo/disponible).

`orders.estado_servicio`: `abierta`, `en_preparacion`, `servida`,
`anulada` — `cerrada` nunca aparece en este módulo (existe en el backend
por compatibilidad futura, el frontend no necesita contemplarla).

---

## G. Responsive

- **Desktop/tablet-landscape:** dos zonas simultáneas en el Detalle de
  Orden (catálogo | panel de orden fijo a la derecha). Vista de Mesas y
  Cocina en grilla/lista completa.
- **Tablet-portrait/teléfono:** catálogo a pantalla completa con un
  resumen flotante del panel de orden (badge con cantidad de ítems +
  total), que se expande al tocarlo — no dos columnas simultáneas, no
  entran.

---

## H. Mapeo Frontend → API (contratos exactos, verificados)

### `POST /orders`
```json
{
  "client_request_id": "uuid",
  "location_id": "uuid",
  "tipo": "mesa" | "mostrador",
  "table_id": "uuid",
  "items": []
}
```
`table_id` obligatorio en la práctica si `tipo=mesa` (422 si falta),
rechazado si `tipo=mostrador` y se envía. `items` opcional, se puede
crear vacía (decisión D ya cerrada). Devuelve `OrderDetailResponse`
(§H.4).

### `POST /orders/{id}/items`
```json
{
  "client_request_id": "uuid",
  "product_id": "uuid",
  "cantidad": "1",
  "product_variant_id": null,
  "comentario": null,
  "modifier_ids": []
}
```
`modifier_ids`: array plano de UUIDs — el precio se copia server-side en
ese instante (snapshot ya implementado).

### `GET /orders` — query params reales
`estado` (string, **sin validación en backend — el frontend debe
restringirlo a un `enum` conocido en su propio código**), `location_id`,
`table_id`, `fecha` (`YYYY-MM-DD`), `limit` (default 50, max 200),
`offset`. Todos combinables con AND. Response:
```json
{ "items": [ /* OrderResponse[], SIN items[] anidados */ ], "total": 2 }
```
Paginación real — `total` es el conteo real de filas filtradas, no
`items.length`; el frontend calcula páginas con `Math.ceil(total/limit)`.

### `GET /orders/{id}` — response completo
`OrderDetailResponse` (extiende `OrderResponse` + `items: OrderItemResponse[]`).
Todos los campos siempre presentes (nunca omitidos, `null` cuando no hay
valor — Pydantic v2). `Decimal` siempre serializa como string
(`"total": "16600.00"`), igual que el Módulo 01 — el cliente API debe
parsearlo, nunca asumir número.

```
OrderResponse: id, company_id, location_id, table_id, tipo,
  numero_diario, estado_servicio, usuario_id, total, descuento_total,
  propina_total, cancellation_reason_id, cancelacion_detalle,
  anulada_en, anulada_por, created_at, updated_at

OrderItemResponse (dentro de items[]): id, order_id, product_id,
  product_variant_id, cantidad, precio_unitario, estado, recipe_id,
  cancellation_reason_id, cancelacion_detalle, comentario,
  modifiers: [{modifier_id, precio_adicional}], enviado_a_cocina_en,
  en_preparacion_en, listo_en, entregado_en, cancelado_en,
  created_at, updated_at
```

Solo `GET /orders/{id}`, `POST /orders` y `POST /orders/{id}/cancel`
devuelven la versión con `items[]` — `GET /orders` (listado) devuelve la
versión liviana sin ítems, por diseño (evita payload innecesario en la
vista de mesas/listado).

### Transiciones de ítem
`POST .../items/{item_id}/send-to-kitchen` (sin body),
`PATCH .../items/{item_id}/kitchen-status` `{"estado": "en_preparacion" | "listo"}`,
`POST .../items/{item_id}/deliver` (sin body),
`POST .../items/{item_id}/cancel` (body con motivo —
`cancellation_reason_id`, permiso resuelto dinámicamente por el backend
según el estado real del ítem).

### `POST /orders/{id}/cancel`
Body con `cancellation_reason_id` (motivo). Cascada de cancelación de
ítems pendientes ya la hace el backend (no el frontend).

### Errores — forma real, uniforme
`{"detail": "..."}` en 403/404/409, y en los 422 de regla de negocio
(ej. `"table_id es obligatorio para órdenes tipo mesa"`) — texto ya
legible en español, el frontend puede mostrarlo directo sin traducir.
**Excepción a tener en cuenta, no verificada explícitamente por Codex:**
un 422 de validación automática de Pydantic (ej. falta un campo
obligatorio del todo) puede traer `detail` como **array** de objetos
`{type, loc, msg}`, no como string — el cliente API debe manejar ambas
formas (`typeof detail === 'string'` vs array) y solo mostrar
directamente al usuario el caso string; el caso array es un bug de
integración del propio frontend (mandó algo mal armado) y debe loguearse
como error técnico, no mostrarse tal cual a un garzón.

---

## I. Permisos — sin cambios respecto a la auditoría §6, reafirmado

7 permisos del Módulo 02, RBAC resuelto en `application/`, frontend solo
oculta/deshabilita (`PermissionGuard`, ya existente).

---

## J. Modelo de estado del frontend

- `AuthContext`, `LocationContext`: reutilizados, sin cambios.
- `OrderContext` (alcance: pantalla de Detalle de Orden): espejo de
  `OrderDetailResponse`, refrescado tras cada mutación propia + polling
  3-4s.
- `CatalogLookup` (nuevo, transversal al modo POS): mapas `id → nombre`
  de productos, variantes y modificadores, construidos una vez al entrar
  al POS desde los endpoints ya existentes del Módulo 01 — necesario
  porque el backend de órdenes no desnormaliza nombres (confirmado).
- Mesas: lista con polling 5-8s, vive en la pantalla de Mesas, no es
  contexto global persistente.
- Estado de "operación en curso" por ítem (mientras se envía/transiciona)
  para deshabilitar el botón correspondiente — previene doble tap, no es
  optimismo de UI.

---

## K. Errores y feedback

Mismo esquema de `05_FRONTEND_MODULE_01_SPEC.md §9`, con la extensión de
§H (detail siempre legible, mostrar directo) y de concurrencia: 409 →
mensaje con el `detail` real + refetch automático del recurso afectado,
nunca un toast genérico de "algo salió mal" cuando el backend ya dio una
razón clara.

---

## L. Performance

- Catálogo (productos/categorías/variantes/modificadores): cacheado una
  vez al entrar al modo POS.
- Polling: 5-8s mesas, 3-4s orden/cocina abierta (D3, cerrado).
- Nunca optimista: apertura de mesa, transiciones de `order_items`,
  cancelaciones, envío a cocina.
- Puede ser instantáneo sin red: búsqueda de productos en el catálogo ya
  cacheado.

---

## M. Criterios de aceptación (representativos)

```
DADO una mesa libre
CUANDO el usuario la toca
ENTONCES se crea la orden (POST /orders con table_id) y navega al
  detalle, mostrando numero_diario asignado.

DADO una orden con 3 ítems en estado NUEVO
CUANDO el usuario toca "Enviar a cocina" y una de las 3 llamadas falla
ENTONCES la orden se refresca desde backend, se muestran 2 ítems en
  RECIBIDO y 1 en NUEVO con el motivo del fallo visible — nunca se
  asume éxito total.

DADO la Vista de Cocina con un ítem en RECIBIDO
CUANDO un usuario con order_items.update_kitchen_status toca "Iniciar
  preparación"
ENTONCES el ítem pasa a EN_PREPARACION (PATCH real, sin optimismo) y
  desaparece de la Vista de Cocina si el filtro solo muestra
  recibido/en_preparacion según corresponda.

DADO una orden SERVIDA
CUANDO se agrega un ítem nuevo
ENTONCES el badge de estado de la orden cambia a EN_PREPARACION,
  reflejando lo que devuelve el backend, sin cálculo propio en frontend.

DADO dos dispositivos abriendo la misma mesa simultáneamente
CUANDO el segundo llega después del primero
ENTONCES recibe el 409 real ("La mesa ya está ocupada"), lo muestra tal
  cual, y refresca la grilla de mesas.
```

---

## N. Estrategia de tests

Mismo estándar que Módulo 01/02 backend: componentes con datos mockeados
para UI pura, hooks de polling y de mutación con cliente API real contra
backend de test (no mocks del cliente HTTP, coherente con la convención
ya corregida en `02_ARCHITECTURE.md §4`), tests específicos de manejo de
fallo parcial en el envío por lote (D2), tests de que ninguna transición
de estado es optimista (se verifica que el UI no cambia hasta la
respuesta real), tests de `CatalogLookup` con productos/modificadores
faltantes del catálogo (¿qué se muestra si un `product_id` de un ítem no
está en el catálogo cacheado — ej. se desactivó después? — debe mostrar
un fallback legible, no romper la pantalla).

---

## O. Gaps informativos (no bloquean, quedan documentados)

- `estado` sin validación en `GET /orders` — mitigado en frontend con
  enum propio, no requiere tocar backend.
- Sin nombres desnormalizados — mitigado con `CatalogLookup` en frontend.
- Forma de `detail` en 422 automático de Pydantic (array) vs de negocio
  (string) — no verificada con un ejemplo real de la primera, el cliente
  API debe manejar ambos casos defensivamente (§H).

**CODE-READY: SÍ.** No autorizado para desarrollo — pendiente de tu
revisión final de este documento.