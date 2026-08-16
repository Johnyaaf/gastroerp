# GastroERP — Modelo de Base de Datos

**Versión:** 0.4 — corregido tras auditoría post-Bloque 2 de frontend (rol único, 24 permisos reales)
**Depende de:** 01_PRODUCT_REQUIREMENTS.md v0.2, 02_ARCHITECTURE.md v0.3
**Motor:** PostgreSQL 17, esquema compartido, con `company_id` como
identificador de tenant en cada tabla que corresponda (ver decisión 1.1 de
02_ARCHITECTURE.md — decisión tomada, RLS queda como deuda técnica explícita).

Convención: toda tabla de negocio (excepto catálogos globales del sistema
como `units_of_measure` o `permissions`) incluye `company_id UUID NOT NULL`
como identificador de tenant, con un índice compuesto que lo incluye como
primer componente. **Corregido en auditoría Code-Ready:** el identificador de
tenant se llama literalmente `company_id` en todas las tablas — no existe ni
existirá una columna separada llamada `tenant_id`; el documento anterior usaba
ambos nombres de forma intercambiable, lo cual es una fuente de confusión real
para quien implemente. Toda tabla incluye `created_at, updated_at`. El
mecanismo de desactivación varía por tipo de entidad — ver 02_ARCHITECTURE.md
§1.6 para la regla completa (no existe una columna `deleted_at` genérica en
este esquema).

Este documento describe entidades y relaciones a nivel de diseño. Los tipos
exactos (por ejemplo `NUMERIC(12,4)` vs `NUMERIC(14,6)` para cantidades de
receta) se terminan de afinar al escribir las migraciones de Alembic en Fase 2,
no se congelan aquí.

---

## 1. Diagrama de relaciones (vista lógica)

```mermaid
erDiagram
    COMPANIES ||--o{ LOCATIONS : tiene
    COMPANIES ||--o{ USERS : emplea
    COMPANIES ||--o{ ROLES : "tiene su propia copia de"
    USERS ||--o{ USER_LOCATIONS : autorizado_en
    LOCATIONS ||--o{ USER_LOCATIONS : autoriza_a
    USERS }o--o{ ROLES : asignado
    ROLES ||--o{ ROLE_PERMISSIONS : otorga
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : incluida_en

    CATEGORIES ||--o{ PRODUCTS : agrupa
    PRODUCTS ||--o{ PRODUCT_VARIANTS : tiene
    PRODUCTS ||--o| RECIPES : puede_tener
    RECIPES ||--o{ RECIPE_ITEMS : compuesta_por
    RECIPE_ITEMS }o--|| INGREDIENTS : usa
    PRODUCTS ||--o{ PRODUCT_MODIFIERS : admite

    LOCATIONS ||--o{ TABLES : tiene
    TABLES ||--o{ ORDERS : recibe
    ORDERS ||--o{ ORDER_ITEMS : contiene
    ORDER_ITEMS ||--o{ ORDER_ITEM_MODIFIERS : con
    ORDER_ITEMS }o--|| PRODUCTS : referencia
    ORDER_ITEMS ||--o{ KITCHEN_TICKETS : genera

    KITCHEN_STATIONS ||--o{ KITCHEN_TICKETS : procesa

    ORDERS ||--o{ PAYMENTS : cobrado_con
    PAYMENTS }o--|| PAYMENT_METHODS : usa

    LOCATIONS ||--o{ CASH_REGISTERS : tiene
    CASH_REGISTERS ||--o{ CASH_SESSIONS : abre
    CASH_SESSIONS ||--o{ CASH_MOVEMENTS : registra

    INGREDIENTS ||--o{ INVENTORY_MOVEMENTS : afecta
    ORDER_ITEMS ||--o{ INVENTORY_MOVEMENTS : origina

    SUPPLIERS ||--o{ PURCHASE_ORDERS : recibe
    PURCHASE_ORDERS ||--o{ PURCHASE_ITEMS : contiene
    PURCHASE_ORDERS ||--o{ PURCHASES : recepcionada_en
    PURCHASES ||--o{ INVENTORY_MOVEMENTS : origina

    USERS ||--o{ AUDIT_LOGS : ejecuta
```

---

## 2. CORE

### `companies`
Empresa dueña del o los restaurantes (el tenant lógico de negocio).
- `id UUID PK`
- `razon_social`, `rut` (con DV validado — reutilizar validador módulo 11)
- `plan` (`lite` / `pro`, en línea con el patrón que ya usas en VANTIS, aunque
  este es un proyecto separado)
- `activo BOOLEAN`

### `locations`
Local físico de una empresa. El MVP tiene una sola fila aquí, pero el modelo
soporta N desde el día uno.
- `id UUID PK`, `company_id FK`
- `nombre`, `direccion`, `zona_horaria`, `moneda`

### `users`
- `id UUID PK`, `company_id FK`, `role_id FK` — **corregido, cierre de
  auditoría post-Bloque 2 de frontend:** un usuario tiene exactamente **un**
  rol, vía FK directa en `users`, no una relación N a N. Esta ya era la
  implementación real desde el Incremento 1 del backend (`role_id NOT NULL`
  en `users`, sin tabla `user_roles`), pero nunca se retro-documentó aquí —
  el texto anterior de este documento seguía prometiendo multi-rol. Se
  formaliza como decisión cerrada: no hay ningún caso de uso real hoy que
  requiera que un usuario tenga más de un rol simultáneo.
- `email UNIQUE por company_id`, `password_hash`, `nombre`
- `activo BOOLEAN`

### `user_locations`
**Nueva — entidad faltante detectada en auditoría Code-Ready.** La pantalla
D.4 del Módulo 01 exige "locales autorizados" por usuario, pero no existía
tabla que lo modelara. Asociación N a N entre `users` y `locations`.
- `id UUID PK`, `user_id FK`, `location_id FK`
- `UNIQUE(user_id, location_id)` — no tiene sentido autorizar dos veces el
  mismo local al mismo usuario.
- **Regla de negocio (cierre P.3/P.5, no expresable como constraint simple de
  PostgreSQL — se aplica en `application/` y se cubre con test):** todo
  usuario debe tener al menos un local autorizado, incluido ADMIN. Se
  garantiza creando el primer `user_locations` en la misma transacción que
  crea el usuario, y bloqueando la desactivación del último local autorizado
  de un usuario (mismo patrón que "no desactivar el único local activo de la
  empresa"). Para ADMIN esta fila existe por consistencia de datos, pero la
  autorización efectiva de ADMIN no depende de ella (ver 02_ARCHITECTURE §3).

### `roles`
**Corregido en auditoría Code-Ready:** `roles` pasa a tener `company_id FK`
— cada empresa tiene su propia copia de los 6 roles del sistema
(ADMIN, GERENTE, CAJERO, GARZÓN, COCINA, BODEGA), sembrada automáticamente al
crear la empresa. Esto corrige un problema real de aislamiento: con `roles`
global, editar la matriz de permisos de un rol en una empresa afectaría a
todas las empresas del sistema.
- `id UUID PK`, `company_id FK`, `codigo` (`ADMIN, GERENTE, CAJERO, GARZON,
  COCINA, BODEGA`), `nombre`, `editable BOOLEAN` (`false` para ADMIN)

### `permissions`
Catálogo **global** (sin `company_id`) — representa capacidades fijas del
código (ej. `products.manage`, `locations.manage`), no configuración de
negocio. Son **24 códigos reales** (no 22 — corregido, ver listado exacto en
04_MODULE_01_SPEC.md §N.1, actualizado tras auditoría post-Bloque 2).
- `id UUID PK`, `codigo` (único, ej. `products.manage`), `modulo`, `descripcion`

### `role_permissions`
- `role_id FK` (a un rol de una empresa específica), `permission_id FK` (al
  catálogo global). **No existe tabla `user_roles`** — ver corrección en
  `users` arriba.

---

## 3. PRODUCTOS

### `categories`
Jerárquica (`parent_id` autorreferencial).

### `units_of_measure`
Catálogo (`kg, g, l, ml, un`, etc.). Candidato a tabla global compartida entre
tenants si se valida que no requiere personalización por restaurante.

### `products`
- `id UUID PK`, `company_id FK`, `category_id FK`
- `nombre`, `sku`, `precio_venta`, `tiene_receta BOOLEAN`
- `kitchen_station_id FK` — estación de cocina a la que se enruta este
  producto al enviarse a comanda (decisión 1.5 de la revisión de Fase 0:
  el ruteo se decide a nivel de producto, no de ingrediente).
- `activo BOOLEAN`, `disponible BOOLEAN` (disponibilidad operativa, distinta
  de "activo" que es catálogo)

### `product_variants`
- `id UUID PK`, `product_id FK`
- `nombre` (ej. "Grande"), `precio_venta_override`, `sku`
- `recipe_id FK NULLABLE` — si es nula, la variante hereda la receta del
  producto base; si está definida, la variante tiene su propia receta
  independiente (ej. hamburguesa doble vs simple). Decisión de modelado
  resuelta en la revisión de Fase 0.
- `kitchen_station_id FK NULLABLE` — override opcional de la estación del
  producto base, para variantes que se preparan en otro lugar.

### `ingredients`
- `id UUID PK`, `company_id FK`
- `nombre`, `unit_of_measure_id FK`
- `stock_actual NUMERIC` (desnormalizado, se actualiza transaccionalmente —
  ver 02_ARCHITECTURE 1.4)
- `costo_promedio_ponderado NUMERIC`
- `stock_minimo NUMERIC`

### `recipes`
- `id UUID PK`, `product_id FK`
- `version INT`, `vigente_desde`, `vigente_hasta` (versionado, ver regla en
  01_PRODUCT_REQUIREMENTS 5.7 — el costo histórico de una venta no cambia si
  se edita la receta después)
- `rendimiento_porciones INT`

### `recipe_items`
- `id UUID PK`, `recipe_id FK`, `ingredient_id FK`
- `cantidad NUMERIC`, `unit_of_measure_id FK`
- `merma_pct NUMERIC` (merma normal de preparación)
- `es_opcional BOOLEAN`, `es_descontable BOOLEAN`

### `modifier_groups`
Corrige un vacío detectado en la revisión de Fase 0: los modificadores no son
una lista plana, se agrupan con reglas de selección.
- `id UUID PK`, `company_id FK`
- `nombre` (ej. "Extras", "Punto de cocción")
- `tipo_seleccion` (`unica`, `multiple`)
- `obligatorio BOOLEAN`, `min_selecciones INT`, `max_selecciones INT`

### `modifiers`
- `id UUID PK`, `modifier_group_id FK`
- `nombre` (ej. "Sin cebolla", "Extra queso"), `precio_adicional`
- `ingredient_id FK NULLABLE`, `cantidad_ingrediente NULLABLE` (si el
  modificador impacta consumo de inventario, ej. "extra queso" agrega
  ingrediente; "sin cebolla" en cambio anula un `recipe_item` existente vía
  `es_descontable = false` en tiempo de venta, no vía esta tabla)

### `product_modifiers`
Asociación N a N entre `products` (o `product_variants`) y `modifier_groups`
aplicables a ese producto.

---

## 4. POS

### `tables`
- `id UUID PK`, `location_id FK`, `numero`, `nombre`, `zona`, `capacidad`
- `posicion_x NUMERIC`, `posicion_y NUMERIC` (coordenadas para el plano de
  salón en el frontend)
- `estado` (`libre, ocupada, reservada, en_pago`)

### `orders`
- `id UUID PK`, `location_id FK`, `table_id FK NULLABLE` (nulo si es mostrador
  o delivery)
- `client_request_id UUID UNIQUE` — generado en el dispositivo del garzón;
  permite reintentar el envío sin duplicar la orden si se pierde la respuesta
  de red (base mínima de idempotencia para offline, ver revisión Fase 0 §1.8).
- `tipo` (`mesa, mostrador, delivery`)
- `estado_servicio` (`abierta, en_preparacion, servida, cerrada, anulada`) —
  **corregido en revisión de Fase 0 (§1.2):** este campo solo describe el
  ciclo de vida operativo/servicio. El estado de cobro NO vive aquí, se
  calcula (ver abajo).
- `usuario_id FK` (garzón/cajero que la abrió)
- `total`, `descuento_total`, `propina_total`
- `cerrada_en`, `anulada_en`, `anulada_por`, `motivo_anulacion`

**Estado de cobro (derivado, no almacenado como fuente de verdad):**
`sin_cobrar` si `SUM(payments.monto) = 0`, `parcialmente_cobrada` si
`0 < SUM(payments.monto) < total`, `cobrada` si `SUM(payments.monto) >= total`.
Se expone como campo calculado en la capa `application/`, nunca se persiste
duplicado para evitar desincronización con la tabla `payments`.

### `order_items`
- `id UUID PK`, `order_id FK`, `product_id FK`, `product_variant_id FK NULLABLE`
- `client_request_id UUID UNIQUE` (misma razón que en `orders`)
- `cantidad`, `precio_unitario`, `descuento`
- `estado` (`nuevo, recibido, en_preparacion, listo, entregado, cancelado`) —
  **única fuente de verdad del estado del ítem** (ver corrección §1.3:
  `kitchen_tickets` ya no duplica este campo).
- `recipe_id FK NULLABLE` (referencia a la versión de receta usada, para que
  el costo quede fijado históricamente)
- `cancellation_reason_id FK NULLABLE`, `cancelacion_detalle` (texto libre,
  solo se usa junto al motivo "Otro")
- `comentario` (texto libre para cocina)

### `order_item_modifiers`
- `id UUID PK`, `order_item_id FK`, `modifier_id FK`

---

## 5. COCINA

### `kitchen_stations`
- `id UUID PK`, `location_id FK`, `nombre` (cocina, barra, despacho)

### `kitchen_tickets`
**Corregido en revisión de Fase 0 (§1.3):** ya no tiene columna `estado`
propia. `order_items.estado` es la única fuente de verdad; esta tabla es una
proyección de solo lectura para el KDS, con timestamps.
- `id UUID PK`, `order_item_id FK`, `kitchen_station_id FK`
- `recibido_en`, `en_preparacion_en`, `listo_en`, `entregado_en` (timestamps
  para medir tiempos reales de preparación, requerido por 01_PRODUCT_REQUIREMENTS
  5.4; se completan cuando cambia `order_items.estado`, en la misma
  transacción del caso de uso que hace ese cambio)

---

## 6. CAJA

### `payment_methods`
Catálogo (`efectivo, débito, crédito, transferencia`, etc.)

### `pos_terminals`
Nueva en la revisión de Fase 0 (§1.9): catálogo de terminales de cobro para
poder conciliar por terminal específica (ej. lote de Transbank).
- `id UUID PK`, `location_id FK`, `nombre`, `proveedor`, `codigo_comercio`

### `payments`
**Corregido en revisión de Fase 0 (§1.1):** esta tabla registra el COBRO
(cómo se pagó), no si el dinero efectivamente llegó — eso es
`payment_reconciliations`. Una orden puede tener varios `payments` (pagos
parciales o divididos por medio de pago).
- `id UUID PK`, `order_id FK`, `payment_method_id FK`, `pos_terminal_id FK NULLABLE`
- `monto`, `fecha_hora`
- `numero_operacion`, `codigo_autorizacion`, `referencia_transferencia`
  (nulables según medio de pago)
- `cash_session_id FK`, `usuario_id FK`
- `anulado BOOLEAN`, `anulado_en`, `anulado_por` (un pago se anula, nunca se
  borra, para no perder trazabilidad de un cobro fallido)

### `payment_reconciliations`
Nueva en la revisión de Fase 0 (§1.1): responde "¿el dinero efectivamente
apareció donde debía?", separado del hecho de que la venta se cobró.
- `id UUID PK`, `payment_id FK`
- `estado` (`pendiente, conciliado, con_diferencia`)
- `monto_esperado`, `monto_conciliado`, `diferencia`
- `conciliado_en`, `conciliado_por`, `observacion`

### `cash_registers`
Caja física/lógica de un local.
- `id UUID PK`, `location_id FK`, `nombre`

### `cash_sessions`
Turno de caja.
- `id UUID PK`, `cash_register_id FK`, `usuario_apertura_id FK`
- `fondo_inicial`, `abierta_en`, `cerrada_en`
- `efectivo_esperado`, `efectivo_contado`, `diferencia`
- `usuario_cierre_id FK NULLABLE`

### `cash_movements`
Ingresos/egresos manuales dentro de un turno (no ventas, que ya están en
`payments`).
- `id UUID PK`, `cash_session_id FK`, `tipo` (`ingreso, egreso, retiro`)
- `monto`, `motivo`, `usuario_id FK`

---

## 7. INVENTARIO

### `cancellation_reasons`
Nueva en la revisión de Fase 0 (§1.7): catálogo controlado, no texto libre,
para que las mermas sean reportables por motivo.
- `id UUID PK`, `codigo` (`producto_preparado_insumos_usados`,
  `insumos_recuperables`, `error_preparacion`, `otro`), `nombre`, `activo`

### `inventory_movements`
**Insert-only**, nunca UPDATE ni DELETE físico (ver 02_ARCHITECTURE 1.4).
**Corregido en revisión de Fase 0 (§1.6):** se reemplaza la referencia
polimórfica original por columnas nulables con FK real, porque PostgreSQL no
puede garantizar integridad referencial sobre un par `tipo + id` genérico.
- `id UUID PK`, `ingredient_id FK`
- `tipo` (`COMPRA, VENTA_CONSUMO_RECETA, MERMA, AJUSTE_POSITIVO,
  AJUSTE_NEGATIVO, INVENTARIO_FISICO, DEVOLUCION_COMPRA, DEVOLUCION_VENTA,
  TRANSFERENCIA`)
- `order_item_id FK NULLABLE` — origen si `tipo` es venta/consumo/cancelación
- `purchase_receipt_item_id FK NULLABLE` — origen si `tipo` es compra/devolución
- `inventory_count_item_id FK NULLABLE` — origen si `tipo` es ajuste por conteo físico
- `cancellation_reason_id FK NULLABLE` — origen si `tipo` es MERMA
- `movimiento_reversa_de_id FK NULLABLE` (auto-referencia, para trazar
  reversas, ver regla 4.1 de PRD)
- **CHECK constraint:** exactamente una de las columnas de origen anteriores
  debe estar no nula (nunca cero, nunca más de una) — se aplica según `tipo`.
  Ver regla de integridad §10.6: `DEVOLUCION_COMPRA`/`DEVOLUCION_VENTA`
  reutilizan `purchase_receipt_item_id`/`order_item_id`; `TRANSFERENCIA`
  queda como deuda documentada, sin columna de origen todavía.
- `cantidad`, `unit_of_measure_id FK`
- `costo_unitario`, `stock_anterior`, `stock_posterior`
- `usuario_id FK`, `observacion`

### `inventory_counts`
Conteo físico periódico.
- `id UUID PK`, `location_id FK`, `fecha`, `usuario_id FK`, `estado`

### `inventory_count_items`
- `id UUID PK`, `inventory_count_id FK`, `ingredient_id FK`
- `stock_sistema`, `stock_contado`, `diferencia`

---

## 8. COMPRAS

### `suppliers`
- `id UUID PK`, `company_id FK`, `nombre`, `rut`, `condiciones_pago`

### `purchase_orders`
- `id UUID PK`, `supplier_id FK`, `estado`, `fecha`

### `purchase_items`
- `id UUID PK`, `purchase_order_id FK`, `ingredient_id FK`, `cantidad_pedida`,
  `costo_unitario_estimado`

### `purchases`
Recepción real (puede ser parcial respecto a la orden).
- `id UUID PK`, `purchase_order_id FK NULLABLE`, `supplier_id FK`, `fecha`,
  `numero_documento`

### `purchase_receipt_items`
- `id UUID PK`, `purchase_id FK`, `ingredient_id FK`, `cantidad_recibida`,
  `costo_unitario_real`

---

## 9. TRANSVERSAL

### `audit_logs`
- `id UUID PK`, `company_id FK`, `usuario_id FK`, `fecha`
- `accion`, `modulo`, `entidad`, `entidad_id`
- `valor_anterior JSONB`, `valor_nuevo JSONB`, `ip`

### `expenses`, `customers`
Se dejan como tablas mínimas de soporte (gasto operativo no ligado a compra de
insumos; datos básicos de cliente para boleteo), sin desarrollo funcional
profundo en el MVP — evitar sobre-construir estos módulos ahora.

---

## 10. Reglas de integridad no negociables

1. `inventory_movements` es append-only a nivel de aplicación (la capa
   `application/` nunca expone un caso de uso de "editar movimiento"; solo
   "crear movimiento de reversa").
2. Todo movimiento de inventario y su correspondiente actualización de
   `ingredients.stock_actual` ocurren en la misma transacción de base de
   datos, con `SELECT ... FOR UPDATE` sobre la fila del insumo para evitar
   condiciones de carrera en hora punta.
3. `recipe_items` referencia siempre a través de `recipes.version`: una venta
   histórica nunca cambia de costo porque alguien edite la receta hoy.
4. Ninguna tabla de negocio permite DELETE físico salvo catálogos puramente
   de configuración sin historial (ej. `payment_methods` antes de tener
   pagos asociados). **Corregido en auditoría Code-Ready:** el mecanismo NO es
   una columna genérica `deleted_at` (ninguna tabla la tiene) — es `activo`
   para maestros, campos de estado específicos para transaccionales, y
   append-only/versionado donde corresponde (ver detalle completo en
   02_ARCHITECTURE.md §1.6).
5. Toda tabla con `company_id` (identificador de tenant) tiene ese campo
   indexado como primer componente de sus índices compuestos principales,
   anticipando una futura política de RLS.
6. **Deuda documentada, fuera de alcance del Módulo 01 (detectada en auditoría
   Code-Ready):** los tipos de movimiento `DEVOLUCION_COMPRA`,
   `DEVOLUCION_VENTA` y `TRANSFERENCIA` de `inventory_movements` no tienen
   columna de origen definida todavía. `DEVOLUCION_COMPRA` mapea naturalmente
   a `purchase_receipt_item_id` y `DEVOLUCION_VENTA` a `order_item_id`
   (mismas columnas ya existentes, reutilizadas), pero `TRANSFERENCIA` (entre
   locales) no tiene ninguna entidad que la represente — se requiere una tabla
   `location_transfers` que el Módulo de Inventario deberá diseñar
   explícitamente. No se resuelve aquí porque ninguna de estas tablas se
   construye en el Módulo 01.
7. **Deuda técnica real, detectada al cerrar el Frontend Bloque 5 —
   `product_variants` permite DELETE físico real, no solo desactivación.**
   Contradice la regla general de esta sección (nada de negocio se borra
   físicamente salvo catálogos sin historial). Es seguro hoy porque no existe
   ningún módulo (POS/ventas) que referencie variantes todavía. **Bloqueante
   antes de construir el módulo POS/Ventas:** o bien (a) se cambia el
   endpoint de DELETE a un patrón de desactivación como el resto del sistema,
   o (b) se agrega una validación explícita que impida el DELETE físico en
   cuanto exista al menos un `order_item` referenciando esa variante. No se
   corrige ahora — no hay ningún dato real en riesgo — pero no se debe pasar
   por alto al diseñar el módulo POS.

---

## 11. Próximos pasos

1. Validar el diagrama y las decisiones de modelado pendientes (variantes de
   producto, relación `kitchen_tickets` vs `order_items`).
2. Con los tres documentos (PRD, Arquitectura, Base de Datos) validados por
   ti, recién se inicia la Fase 1 ejecutable: setup del repositorio, Docker
   Compose, esqueleto de capas, y primera migración de Alembic para el módulo
   CORE.

**No se avanza a Fase 1 sin tu validación explícita de estos tres documentos.**