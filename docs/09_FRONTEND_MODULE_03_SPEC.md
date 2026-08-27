# GastroERP — Módulo 03: Frontend de Caja (Auditoría + Especificación)

**Versión:** 2.1 — CODE-READY. Decisión de navegación y los 5 contratos
de verificación técnica, todos confirmados con evidencia real.
**Depende de:** `08_MODULE_03_CAJA_SPEC.md` v1.6, `07_FRONTEND_MODULE_02_SPEC.md`
v1.1.
**No autoriza desarrollo.** Documento de trabajo para tu revisión.

---

## 1. Qué existe realmente en el frontend (Módulos 01/02, sin repetir su
diseño — solo lo relevante como base de este módulo)

Modo POS (`PosLayout`) con navegación interna: Mesas, Orden (catálogo +
panel de pedido + envío a cocina + entrega + cancelación escalonada +
anulación de orden completa), Cocina. `CatalogContext` (nombres de
productos/variantes/modificadores), `CashSessionContext` **no existe
todavía** — se crea en este módulo. `AuthContext`, `LocationContext`,
`PermissionGuard`/`hasAnyPermission`, cliente API con refresh,
`StatusBadge`, `Toast`, `ConfirmDialog`, `Modal`/`Drawer`, `DataTable`
paginado — todo reutilizable sin cambios.

---

## 2. Qué existe realmente en el backend (confirmado por el commit
`61748e0`, no asumido)

- `orders.propina_total`: recalculado server-side, **independiente del
  total de venta** — no se suma a `orders.total` para determinar cuadre.
- Propina **no forma parte de `efectivo_esperado`** al cerrar turno.
- `GET /cash-sessions/{id}/payments` — nuevo, desglose de pagos del turno.
- `GET /cash-sessions/{id}/movements` — nuevo, desglose de movimientos
  del turno.
- `POST /orders/{id}/close` mantiene su contrato ya conocido (cuadre
  exacto contra `orders.total`, sin propina en ese cálculo).
- `cash_registers` tiene CRUD completo en backend, **sin seed** — una
  empresa nueva empieza con cero cajas configuradas.
- Descuentos: `orders.descuento_total` sigue existiendo como campo de
  **solo lectura** desde este módulo — sin ninguna vía de editarlo, GAP
  futuro explícito.

---

## 3. Endpoints reales que este frontend consume

```
GET/POST   /api/v1/cash-registers                 (cash_registers.view/.manage)
PATCH      /api/v1/cash-registers/{id}
POST       /api/v1/cash-registers/{id}/activate
POST       /api/v1/cash-registers/{id}/deactivate
POST       /api/v1/cash-sessions                  (cash_sessions.open)
GET        /api/v1/cash-sessions                  (cash_sessions.view)
GET        /api/v1/cash-sessions/{id}
GET        /api/v1/cash-sessions/{id}/payments     — nuevo
GET        /api/v1/cash-sessions/{id}/movements    — nuevo
POST       /api/v1/cash-sessions/{id}/close        (cash_sessions.close)
POST       /api/v1/cash-sessions/{id}/movements    (cash_sessions.manage_movements)
POST       /api/v1/orders/{id}/payments            (payments.create)
POST       /api/v1/orders/{id}/payments/{id}/void  (payments.void / .void_after_close)
POST       /api/v1/orders/{id}/close               (orders.close)
```

`GET /orders/{id}` sigue trayendo `payments[]` anidado (confirmado desde
v1.5 del backend) — se usa para el panel de cobro dentro de la orden, no
hace falta pedirlo aparte.

---

## 4. Permisos reales (sin cambios respecto a la v1.0 de este documento)

10 permisos, tabla completa ya en `08_MODULE_03_CAJA_SPEC.md §G` — no se
repite aquí. Mapeo a pantalla en la sección 7.

---

## 5. Componentes reutilizables vs. nuevos

**Reutilizados sin cambios:** todos los listados en la sección 1, más
`CancellationModal` genérico del Módulo 02 (para anular un pago, mismo
contrato de motivo obligatorio).

**Nuevos, necesarios:**
- `CashSessionContext` — turno actual del usuario/local.
- `CashRegisterPicker`/CRUD simple (patrón estándar del Módulo 01,
  reutilizando `DataTable`+`Drawer`) — necesario porque no hay seed.
- `PaymentPanel` (dentro de `OrdenPosPage`) — registrar pago, mostrar
  saldo, propina separada, vuelto.
- `CashSessionSummary` — resumen de turno con desglose de pagos y
  movimientos (usa los 2 endpoints nuevos).
- `StatusBadge` extendido para `cash_sessions.estado`.

---

## 6. Flujo UX propuesto

```
Usuario entra al modo POS
  → ¿tiene turno abierto? (CashSessionContext)
     NO → ¿hay cajas configuradas en el local?
            NO → "No existen cajas configuradas" + botón "Crear caja"
                 (solo si cash_registers.manage)
            SÍ → seleccionar caja, ingresar fondo inicial, abrir turno
     SÍ → sigue directo al modo POS normal (Mesas/Orden/Cocina)

Dentro de una orden SERVIDA (OrdenPosPage)
  → botón "Cobrar" (visible solo con turno abierto + payments.create)
  → panel de cobro: total de venta, pagos ya registrados, saldo
    pendiente (SIN incluir propina en este cálculo)
  → seleccionar medio de pago, ingresar monto (o monto recibido si es
    efectivo), ingresar propina por separado
  → registrar pago → backend calcula vuelto y actualiza propina_total
  → repetir si el pago fue parcial, hasta saldo = 0
  → botón "Cerrar orden" se habilita SOLO cuando el backend confirma
    saldo = 0 (nunca calculado en el cliente)
  → POST /orders/{id}/close

Cierre de turno
  → "Cerrar turno" → ingresar efectivo contado
  → backend calcula efectivo_esperado y diferencia (sin propinas)
  → mostrar desglose real (GET .../payments, GET .../movements) antes de
    confirmar, no solo el número final
```

---

## 7. Pantallas necesarias

### 7.1 Apertura de turno / "sin cajas configuradas"
Ya descrito en el flujo. Si no hay cajas: mensaje + CTA condicionado a
permiso, no un error genérico.

### 7.2 Gestión de cajas (CRUD)
**CERRADO (Opción A):** vive en el panel administrativo del Módulo 01,
junto a Locales y Medios de pago — mismo patrón de configuración de baja
frecuencia ya establecido. Patrón estándar (`DataTable`+`Drawer`,
activar/desactivar). Formulario de creación de 2 campos únicamente
(confirmado): `location_id`, `nombre` (1-100 caracteres) — **no pide
fondo inicial**, eso se ingresa recién al abrir el turno.

### 7.3 Panel de cobro (dentro de `OrdenPosPage`)
Ya descrito. Propina **siempre visualmente separada** de la venta —
nunca sumada al total mostrado como "cuadre". **Contrato confirmado:**
la propina se envía en el mismo `POST /orders/{id}/payments`, campo
`propina` (opcional, default `"0"`, `>= 0` o 422), junto a
`cash_session_id`, `payment_method_id`, `monto_recibido`. No hay
endpoint ni permiso separado — un solo formulario, un solo submit:
```
Venta:            $20.000
Pagos registrados: $20.000
Saldo pendiente:        $0
────────────────────────
Propina (informativo, no afecta el cuadre): $2.000
```
Cada `PaymentResponse` trae su propio campo `propina` — el panel puede
mostrar la propina de cada pago individual, no solo el total de la orden
(`orders.propina_total`, la suma de las propinas activas).

### 7.4 Anulación de pago
Igual que la v1.0 de este documento — botón condicionado a
`payments.void`/`payments.void_after_close` según `orders.estado_servicio`.

### 7.5 Turno actual / Movimientos
Lista de movimientos del turno (`GET .../movements`), botón agregar
(`cash_sessions.manage_movements`).

### 7.6 Cierre de turno
Formulario de `efectivo_contado` + desglose real de pagos/movimientos
(`GET .../payments`, `GET .../movements`, ambos `Page[T]` estándar,
`limit`/`offset`) antes de confirmar — no un resumen ciego. **Confirmado:
no existe un endpoint que agregue el total de propinas del turno** — el
frontend suma client-side sobre los `items[].propina` de
`GET .../payments` (decisión explícita del backend documentada, no un
gap a resolver: se decidió no construir un DTO de resumen agregado
nuevo). Mismo criterio para separar visualmente propinas del cálculo de
`efectivo_esperado`/`diferencia`, que el backend ya calcula sin ellas.

### 7.7 Historial de turnos
Lista paginada de `cash_sessions` (filtros: `cash_register_id`,
`location_id`, `estado`, `limit`, `offset` — confirmados explícitamente
por vos en este mensaje, ya no es VERIFICAR). Simple, sin análisis
cruzado (ya acordado, MVP).

---

## 8. Estados, permisos y comportamiento por rol

Sin cambios respecto a lo ya definido en `08_MODULE_03_CAJA_SPEC.md §G` —
ADMIN todo, GERENTE todo salvo `payments.void_after_close`, CAJERO cobra
y gestiona su turno sin anular pagos, GARZÓN cobra y cierra pero no
abre/gestiona turno, COCINA/BODEGA ninguno.

---

## 9. Errores y concurrencia

Mismo esquema ya establecido: `{"detail": "..."}` uniforme, ninguna
operación optimista, 409 en conflictos de turno/cierre duplicado.
**Confirmado — 422 de cuadre no exacto, texto plano interpolado, no
estructurado:**
```json
{"detail": "Faltan $6000 para cuadrar el total de la orden"}
{"detail": "Hay un excedente de $2000 sobre el total de la orden"}
```
El frontend muestra el `detail` directo (ya es legible en español, mismo
patrón que todo el sistema) — no intenta parsear el monto del string para
recalcularlo, solo lo despliega tal cual.

---

## 10. Polling / refresco

**Ninguno necesario.** A diferencia de Mesas/Cocina (coordinación en
tiempo real entre dispositivos), el cobro es una operación síncrona
donde el usuario espera la respuesta — refetch inmediato tras cada
mutación alcanza, no hace falta polling de fondo.

---

## 11. Integración con Módulo 02

El botón "Cobrar" se agrega a `OrdenPosPage` ya existente, condicionado a
`estado_servicio = servida` — no se crea una segunda vista de la orden.
El panel de cobro lee `payments[]` de la misma respuesta `GET /orders/{id}`
que el Módulo 02 ya usa. Ningún componente de órdenes se duplica.

---

## 12. Decisión del Product Owner — CERRADA

**CRUD de cajas: Opción A confirmada.** Vive en el panel administrativo
del Módulo 01, junto a Locales y Medios de pago. Sin ninguna otra
decisión de negocio abierta.

---

## 13. Contratos técnicos — TODOS CONFIRMADOS con evidencia real

1. **Propina:** campo `propina` en el mismo `POST /orders/{id}/payments`
   (opcional, default `"0"`, `>= 0`). Sin endpoint ni permiso aparte.
2. **422 de cuadre:** texto plano interpolado,
   `{"detail": "Faltan $<monto> para cuadrar..."}` /
   `{"detail": "Hay un excedente de $<monto>..."}`.
3. **Propina por pago Y por orden:** `PaymentResponse.propina` (cada
   pago) + `OrderResponse.propina_total` (suma de pagos activos). Sin
   agregado de turno/período server-side — se suma client-side.
4. **`GET /cash-sessions/{id}/payments`** → `Page[PaymentResponse]`
   (campos completos listados arriba). **`GET /cash-sessions/{id}/movements`**
   → `Page[CashMovementResponse]` (`id, cash_session_id, tipo, monto,
   motivo, usuario_id, created_at`). Ambos paginados estándar.
5. **`POST /cash-registers`:** body de 2 campos (`location_id`,
   `nombre`), sin fondo inicial.

**CODE-READY: SÍ.** Sin decisiones de negocio pendientes, sin contratos
sin verificar. Listo para autorizar a Codex.

---

## Resumen de esta entrega

Todo cerrado — CRUD de cajas en el panel del Módulo 01, propina como
campo del mismo `POST .../payments`, error de cuadre con texto plano
interpolado, ambos endpoints de desglose confirmados campo por campo, y
formulario de caja de solo 2 campos. **Sin nada pendiente.** El
documento queda **Code-Ready**, listo para el prompt de autorización a
Codex.