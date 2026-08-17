# GastroERP — Auditoría Frontend POS del Módulo 02

**Versión:** 0.2 — Decisiones D1-D4 CERRADAS por el Product Owner. Pendiente
de verificación de contratos reales del backend (§1) antes de producir
`07_FRONTEND_MODULE_02_SPEC.md` Code-Ready.
**Nota de método:** este entorno no tiene acceso al backend corriendo en tu
máquina. Los endpoints y contratos de abajo salen de lo que Codex reportó
explícitamente en los 3 incrementos (citado, no recordado de memoria).
Donde el detalle reportado es insuficiente, lo marco como **VERIFICAR** —
antes de la especificación Code-Ready final, uno de los dos (vos o Codex)
debe confirmarlo contra `/docs` real.

---

## 1. Auditoría del backend real

### Endpoints confirmados (del resumen consolidado del Incremento 3)

```
POST   /api/v1/orders                                    orders.create
GET    /api/v1/orders                                     orders.view
GET    /api/v1/orders/{id}                                 orders.view
POST   /api/v1/orders/{id}/cancel                            orders.cancel
POST   /api/v1/orders/{id}/items                              order_items.manage
POST   /api/v1/orders/{id}/items/{item_id}/send-to-kitchen
PATCH  /api/v1/orders/{id}/items/{item_id}/kitchen-status       order_items.update_kitchen_status
POST   /api/v1/orders/{id}/items/{item_id}/deliver                order_items.deliver
POST   /api/v1/orders/{id}/items/{item_id}/cancel                   permiso dinámico según estado (§O)
```

**Cambios de contrato confirmados durante la construcción (no están en la
versión original de `06_MODULE_02_SPEC.md §H`, hay que usar estos, no los
viejos):**
- `OrderItemResponse.modifiers`: `list[{modifier_id, precio_adicional}]` —
  reemplaza el `modifier_ids` original, refleja el snapshot de precio
  (v1.2 del spec).
- `PATCH .../kitchen-status` recibe body `{"estado": "en_preparacion" |
  "listo"}`.
- `POST .../items/{item_id}/cancel`: el permiso ya no es estático — el
  caso de uso decide entre `order_items.manage` u
  `order_items.cancel_in_progress` según el estado real del ítem (§O).

### No confirmados explícitamente — **VERIFICAR contra `/docs` antes de
Code-Ready**

- Forma exacta del body de `POST /orders` (¿`tipo`, `table_id` opcional,
  se puede mandar sin ítems según decisión D?).
- Forma exacta del body de `POST /orders/{id}/items` (variante,
  modificadores, cantidad, comentario).
- Query params reales de `GET /orders` — el spec original proponía
  `estado, local, mesa, fecha`, nunca confirmado como implementado tal
  cual.
- Si `GET /orders/{id}` devuelve los `order_items` anidados en la misma
  respuesta, o hay que pedirlos aparte — asumo que sí van anidados (es lo
  único que tiene sentido para una pantalla de detalle de orden), pero no
  está confirmado.
- Si `GET /orders` pagina de verdad (`limit`/`offset`, convención ya
  congelada) — se declaró como intención de diseño, nunca confirmado como
  implementado.
- Forma exacta de la respuesta de error 409 (¿trae algún detalle útil
  para mostrarle al usuario qué cambió, o es un 409 genérico?).

### Gaps de API reales, encontrados por mí al diseñar el flujo (no estaban
en ningún informe de Codex — nadie los buscaba porque el backend nunca se
diseñó pensando en cómo los consume una pantalla)

**G1 — No existe un endpoint para "enviar toda la comanda pendiente de
una vez".** `send-to-kitchen` es por ítem individual
(`/items/{item_id}/send-to-kitchen`). Si un garzón agrega 4 productos y
quiere mandarlos todos juntos a cocina con un solo botón, el frontend
tiene que hacer 4 llamadas, y decidir qué hacer si 3 tienen éxito y una
falla. No es un endpoint faltante que haya que pedirle a Codex que
agregue al backend (eso reabriría un módulo ya cerrado) — es una realidad
de la API actual que el frontend tiene que manejar explícitamente, no
ignorar.

**G2 — No existe ningún endpoint que devuelva "mesas con su orden activa
asociada".** `GET /tables` (Módulo 01) devuelve mesas con su `estado`
(libre/ocupada/...), pero no el `numero_diario` ni el `estado_servicio`
de la orden que la está ocupando. Para pintar "Mesa 3 — Ocupada — Orden
#47, en preparación" en la pantalla de mesas, el frontend tiene que
correlacionar `GET /tables` con `GET /orders` filtrado por local y
estados activos, del lado del cliente. Es viable, pero es una decisión de
diseño que necesita quedar explícita (§14, decisión D4).

---

## 2. Objetivo UX del POS

No lo repito en extenso — ya está bien planteado en tu prompt. Un punto a
remarcar porque cambia decisiones concretas más abajo: el backend de este
módulo **no tiene concepto de "carrito borrador"**. Cada ítem agregado
(`POST .../items`) se persiste de inmediato en estado `nuevo` — no hay un
estado intermedio solo-en-el-navegador antes de tocar el backend. Esto es
en realidad una ventaja de diseño (nada se pierde si el garzón cierra la
pantalla a mitad de un pedido), pero cambia cómo se piensa "el carrito":
no es estado local del frontend, es siempre un reflejo de lo que ya existe
en el backend.

---

## 3. Flujo completo del POS

| Paso | Acción del usuario | Endpoint | Notas |
|---|---|---|---|
| 1 | Entra al POS, ve mesas de su local activo | `GET /tables` + `GET /orders` (correlación cliente, G2) | Local ya resuelto por `LocationContext` existente |
| 2 | Toca una mesa libre → abre orden | `POST /orders` (`tipo: mesa`, `table_id`) | Mesa pasa a ocupada como efecto transaccional (ya en backend) |
| 2b | O toca "Venta mostrador" | `POST /orders` (`tipo: mostrador`) | Sin mesa asociada |
| 3 | Navega categorías/productos (catálogo ya existente del Módulo 01, filtrado a disponibles) | `GET /categories`, `GET /products` (ya existen) | Reutiliza datos, no reinventa |
| 4 | Selecciona producto → variante/modificadores → cantidad → agrega | `POST /orders/{id}/items` | Se persiste de inmediato en `nuevo`, no es borrador local |
| 5 | Revisa el panel de orden actual (ítems en `nuevo`) | — | Puede seguir agregando o cancelar algo antes de enviar |
| 6 | Cancela un ítem antes de enviarlo | `POST .../items/{item_id}/cancel` | Tramo `nuevo`, `order_items.manage` |
| 7 | "Enviar a cocina" — manda TODOS los ítems `nuevo` visibles | N × `POST .../send-to-kitchen` | Ver G1 — sin endpoint batch, frontend itera |
| 8 | (Vista de cocina, ver §14 D1) transiciona estados | `PATCH .../kitchen-status` | `order_items.update_kitchen_status` |
| 9 | Garzón marca "entregado" al llevar el plato | `POST .../deliver` | `order_items.deliver`, nunca cocina |
| 10 | Cancela un ítem ya en preparación/listo | `POST .../items/{item_id}/cancel` | `order_items.cancel_in_progress`, solo GERENTE/ADMIN, motivo obligatorio |
| 11 | Orden llega a `servida` (automático) | — | Frontend solo refleja el estado, no lo dispara |
| 12 | Agrega un ítem tardío a una orden `servida` | `POST .../items` | Vuelve a `en_preparacion` automáticamente (decisión ya cerrada) |
| 13 | Anula la orden completa | `POST /orders/{id}/cancel` | `orders.cancel`, GERENTE/ADMIN, motivo — cascada de cancelación de ítems pendientes ya la hace el backend |
| 14 | **Cobro/cierre** | **Fuera de alcance — Módulo de Caja** | El POS de este módulo termina en `servida`; no hay pantalla de cobro |

---

## 4. Estructura de pantallas (propuesta, sujeta a tu revisión en §14)

- **Vista de Mesas:** grilla de tiles por mesa (número, zona, estado con
  color), tile especial "Venta mostrador". Toca mesa libre → crea orden y
  navega al detalle. Toca mesa ocupada → navega a la orden ya abierta ahí.
- **Vista de Catálogo (dentro de una orden abierta):** categorías como
  tabs/chips horizontales, grid de productos disponibles, buscador con
  debounce (reutiliza el mismo patrón ya construido en el Módulo 01).
- **Panel de Orden Actual:** fijo (no modal) mientras se navega el
  catálogo — lista de ítems con cantidad/variante/modificadores/precio,
  badge de estado por ítem, botón cancelar por ítem (habilitado/
  deshabilitado según permiso y estado real), total, botón "Enviar a
  cocina" (solo si hay ítems `nuevo`), botón "Anular orden" (solo
  GERENTE/ADMIN).
- **Vista de Cocina (ver decisión D1, no la construyo sin tu
  confirmación):** lista/grid de ítems `recibido`/`en_preparacion`
  agrupados por orden, con botones grandes para transicionar estado.

---

## 5. Multiusuario y concurrencia

Aplica sin excepción los principios ya congelados: el backend decide, el
frontend refleja. Concretamente para este módulo:

- **Ninguna transición de estado de ítem es optimista** (a diferencia del
  toggle de disponibilidad del Módulo 01, que sí lo era porque era de
  bajo riesgo) — acá coordina gente real en tiempo real, mostrar algo que
  después se revierte genera confusión operativa real.
- **409 (conflicto):** mensaje explícito "Esto se actualizó desde otro
  dispositivo" + refetch automático del recurso, no un toast genérico de
  error.
- **Mesa que cambia de estado mientras se mira la vista de mesas:**
  resuelto por polling (§12), no por WebSockets (no existen todavía, es
  decisión ya cerrada).
- **Orden cancelada por otro usuario mientras alguien la tiene abierta:**
  el próximo refetch/polling lo revela; se muestra un banner claro, no se
  deja al usuario seguir operando sobre una orden fantasma.

---

## 6. Roles y permisos — mapeo real (7 permisos del Módulo 02, sin inventar ninguno)

| Rol | Puede en este POS |
|---|---|
| ADMIN | Todo |
| GERENTE | Todo, incluida anulación de orden y cancelación en preparación |
| CAJERO | Crear orden, agregar ítems, cancelar solo tramo pendiente, entregar |
| GARZÓN | Igual que CAJERO en este módulo |
| COCINA | Solo `order_items.update_kitchen_status` — **ver decisión D1: sin pantalla propia definida todavía** |
| BODEGA | Ningún permiso de este módulo — no usa este frontend |

---

## 7. Responsive

- **Desktop/tablet-landscape:** layout de 3 zonas simultáneas (mesas o
  catálogo | catálogo de productos | panel de orden fijo a la derecha).
- **Tablet-portrait/teléfono:** no caben 3 zonas — flujo por pasos (mesas
  → catálogo pantalla completa con resumen flotante del carrito → tap
  para expandir panel de orden). No es "administrar Módulo 01 en
  chico" — es un patrón distinto, propio de POS.

---

## 8. Reutilización del Módulo 01

**Se reutiliza sin cambios:** `AuthContext`, `LocationContext`, cliente
API con interceptor de refresh, `PermissionGuard`, `Toast`,
`ConfirmDialog`, `Modal`/`Drawer`, tokens del design system, catálogo de
productos/categorías (mismos endpoints de lectura).

**Necesita extensión:** `StatusBadge` — los estados de `order_items`
(`nuevo/recibido/en_preparacion/listo/entregado/cancelado`) son un set
distinto al que ya maneja (activo/inactivo, disponible/no-disponible).

**Nuevo, específico del POS:** grilla de mesas, panel de orden actual,
selector de variante/modificadores en el momento de agregar un producto
al pedido (distinto del formulario de edición de producto del Módulo 01).

---

## 9. Mapeo Frontend → API

| Acción UX | Endpoint | Permiso | Estado/error relevante |
|---|---|---|---|
| Ver mesas | `GET /tables` (Módulo 01) | `tables.view` | — |
| Ver órdenes activas del local | `GET /orders` | `orders.view` | Correlación cliente con mesas (G2) |
| Abrir mesa / venta mostrador | `POST /orders` | `orders.create` | 409 si la mesa ya está ocupada |
| Ver detalle de orden | `GET /orders/{id}` | `orders.view` | 404 cross-tenant/local |
| Agregar ítem | `POST /orders/{id}/items` | `order_items.manage` | 422 si modificador no asociado al producto |
| Enviar a cocina (por ítem) | `POST .../send-to-kitchen` | `order_items.manage` | **G1 — sin batch, N llamadas** |
| Transicionar cocina | `PATCH .../kitchen-status` | `order_items.update_kitchen_status` | 409 si ya transicionó otro dispositivo |
| Entregar | `POST .../deliver` | `order_items.deliver` | — |
| Cancelar ítem (pendiente) | `POST .../items/{id}/cancel` | `order_items.manage` | motivo requerido |
| Cancelar ítem (en preparación/listo) | `POST .../items/{id}/cancel` | `order_items.cancel_in_progress` | 403 si no tiene el permiso, motivo obligatorio |
| Anular orden completa | `POST /orders/{id}/cancel` | `orders.cancel` | libera mesa, cascada en ítems pendientes |

---

## 10. Modelo de estado del frontend (propuesta)

- `AuthContext`/`LocationContext`: reutilizados sin cambios.
- `OrderContext` (nuevo, con alcance de la pantalla de una orden abierta):
  la orden actual completa (incluidos ítems), no un carrito separado —
  es un espejo del `GET /orders/{id}`, refrescado tras cada mutación.
- Estado de mesas: lista con polling (§12), no contexto global persistente
  — vive en la pantalla de Mesas.
- Catálogo de productos/categorías/modificadores: cacheado al entrar al
  POS (cambia poco durante un turno), reutilizando lo que el cliente API
  del Módulo 01 ya trae.
- Estado de "operación pendiente" por ítem (ej. mientras se envía a
  cocina) para deshabilitar el botón correspondiente y evitar doble
  click — no es optimismo de UI, es solo prevención de doble submit
  (ya cubierto conceptualmente por `client_request_id`, pero la UI igual
  necesita reflejar "enviando...").

---

## 11. Errores y feedback

Mismo esquema ya establecido en `05_FRONTEND_MODULE_01_SPEC.md §9`, con
la extensión de concurrencia de §5 de este documento. Nada nuevo que
inventar aquí — se aplica tal cual.

---

## 12. Performance

- Al entrar al POS: cargar catálogo (categorías/productos/modificadores)
  una vez, cachear durante la sesión de POS.
- Mesas: polling cada 5-8s (propuesta, confirmar en §14 D3) mientras se
  está en la vista de mesas.
- Orden abierta en pantalla: refetch inmediato tras cada mutación propia,
  más polling corto (3-4s, propuesta) mientras permanece abierta — ahí sí
  importa ver rápido si cocina marcó algo `listo`.
- Nunca optimista: apertura de mesa, transición de estado de ítem,
  cancelaciones (todo lo que coordina a otra persona en tiempo real).
- Puede ser instantáneo sin red: búsqueda/filtro de productos en el
  catálogo ya cacheado.

---

## 13. Auditoría de gaps clasificados

**CRÍTICO:** ninguno — nada de lo encontrado impide diseñar o construir
el POS, todo tiene una vía de resolución sin reabrir el backend.

**IMPORTANTE:**
- G1 — sin endpoint batch de envío a comanda, el frontend debe manejar
  envío múltiple y fallos parciales explícitamente.
- G2 — sin endpoint enriquecido de mesas+orden, correlación client-side
  necesaria.
- Alcance de la vista de Cocina indefinido (§14 D1) — sin esta decisión,
  no se puede operar el flujo completo de preparación en la práctica.
- Varios contratos de request/response sin confirmar contra `/docs` real
  (lista completa en §1) — no bloquea el diseño, sí bloquea dar el spec
  por Code-Ready sin esa verificación.

**MENOR:**
- Intervalo exacto de polling (propuesta razonable dada, no urgente).
- Layout exacto de la grilla de mesas (tiles vs. lista) — decisión de
  estilo, no de negocio.

---

## 14. Decisiones — TODAS CERRADAS por el Product Owner

**D1 — Vista de Cocina: CERRADO.** Se incluye, mínima. Debe operar
`recibido → en_preparacion → listo`, las transiciones reales que ya
existen en backend. Sin estaciones visuales, sin métricas, sin alertas
avanzadas — nada de lo que correspondería a un futuro módulo KDS
completo. Solo lo imprescindible para operar lo que el backend ya
construyó.

**D2 — Envío de comanda: CERRADO.** Por lote, con revisión previa: el
usuario agrega varios productos, revisa la orden, un único botón "Enviar
a cocina". Como no existe endpoint batch (G1), el frontend ejecuta las
llamadas individuales necesarias. Debe manejar fallos parciales
explícitamente — no asumir éxito total si una llamada falla, refrescar la
orden desde backend después de la operación, y mostrar con claridad qué
se envió y qué no.

**D3 — Polling: CERRADO.** Vista de mesas: 5-8 segundos. Orden abierta:
3-4 segundos. Sin WebSockets, sin modificar backend.

**D4 — Mesa ↔ orden activa: CERRADO.** Correlación 100% en frontend,
cruzando `GET /tables` + `GET /orders`. No se reabre el backend del
Módulo 02 por esta necesidad.

---

## 15. Contratos pendientes de verificación — lista final, exacta

Ninguno de estos siete puntos se puede dar por asumido en
`07_FRONTEND_MODULE_02_SPEC.md`. Es la única razón por la que ese
documento no se produce todavía:

1. Body exacto de `POST /orders` — campos, cuáles son obligatorios,
   cuáles opcionales (`tipo`, `table_id`, ¿algo más?).
2. Body exacto de `POST /orders/{id}/items` — cómo se envían
   `product_id`, `product_variant_id`, cantidad, comentario, y el array
   de modificadores seleccionados.
3. Query params reales que acepta `GET /orders` (filtros de estado,
   local, mesa, fecha — ¿existen todos, alguno, ninguno?).
4. Si `GET /orders/{id}` devuelve los `order_items` anidados en la misma
   respuesta, o hace falta una llamada aparte.
5. Si `GET /orders` pagina de verdad (`limit`/`offset` funcionando, no
   solo declarado como intención de diseño).
6. Estructura real de un error 409 — ¿trae algún detalle útil para
   mostrarle al usuario qué cambió, o es un conflicto genérico sin
   cuerpo informativo?
7. Forma exacta de `OrderItemResponse` completo (todos los campos, no
   solo los que cambiaron) y de `OrderResponse` completo — para poder
   tipar el cliente API sin adivinar ningún campo.

---

## 16. Prompt para Codex — verificación de contratos (no es un incremento, no programa nada nuevo)

```
Lee AGENTS.md primero. Sigue sus reglas.

Esto NO es un incremento de desarrollo. No modifiques ningún archivo de
código de producción — es exclusivamente una extracción de información
para poder escribir la especificación de frontend.

Necesito el contrato real y exacto de la API del Módulo 02, verificado
contra el código/OpenAPI actual, no de memoria de incrementos anteriores.
Respondé punto por punto, con el JSON real (no descripción en prosa) donde
aplique:

1. Body completo (JSON) que espera POST /orders — todos los campos,
   marcá cuáles son obligatorios y cuáles opcionales.
2. Body completo que espera POST /orders/{id}/items — incluido cómo se
   estructura el array de modificadores seleccionados.
3. Todos los query params que acepta GET /orders realmente (no los que
   "debería" aceptar según el spec original — los que el código acepta
   hoy).
4. Response completo (JSON) de GET /orders/{id} — confirmá explícitamente
   si los order_items vienen anidados ahí o no.
5. Si GET /orders pagina de verdad — pegá un ejemplo real de la respuesta
   con limit/offset aplicado.
6. Body completo de una respuesta 409 real (probalo, no lo describas)
   — ¿tiene algún campo con detalle, o es {"detail": "..."} genérico de
   FastAPI?
7. El schema completo de OrderResponse y OrderItemResponse tal como
   están hoy en el código (pegá las clases Pydantic o el JSON de
   ejemplo completo de /openapi.json para esos dos modelos).

No agregues nada, no cambies nada, no optimices nada que veas de paso.
Si encontrás algo que te parezca un bug mientras revisás esto, anotalo
aparte al final pero no lo toques sin que se te pida explícitamente.
```

Con tu respuesta a esto, cierro `§15` de este documento y recién ahí
escribo `07_FRONTEND_MODULE_02_SPEC.md` como Code-Ready.
