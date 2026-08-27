# GastroERP — Módulo 03: Frontend de Caja (Auditoría + Especificación)

**Versión:** 2.0 — reemplaza la v1.0 anterior, que quedó parcialmente
obsoleta tras el ajuste de backend del commit `61748e0`.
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

### 7.2 Gestión de cajas (CRUD, nuevo — resuelve la nota abierta de la v1.0)
Patrón estándar del Módulo 01 (`DataTable`+`Drawer`, activar/desactivar).
**Decisión de ubicación en la navegación: ver sección 12 (decisiones
pendientes)** — no la resuelvo yo, es una pregunta de arquitectura de
navegación, no de negocio, pero prefiero que la confirmes.

### 7.3 Panel de cobro (dentro de `OrdenPosPage`)
Ya descrito. Propina **siempre visualmente separada** de la venta —
nunca sumada al total mostrado como "cuadre":
```
Venta:            $20.000
Pagos registrados: $20.000
Saldo pendiente:        $0
────────────────────────
Propina (informativo, no afecta el cuadre): $2.000
```

### 7.4 Anulación de pago
Igual que la v1.0 de este documento — botón condicionado a
`payments.void`/`payments.void_after_close` según `orders.estado_servicio`.

### 7.5 Turno actual / Movimientos
Lista de movimientos del turno (`GET .../movements`), botón agregar
(`cash_sessions.manage_movements`).

### 7.6 Cierre de turno
Formulario de `efectivo_contado` + desglose real de pagos/movimientos
(los 2 endpoints nuevos) antes de confirmar — no un resumen ciego.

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
operación optimista, 409 en conflictos de turno/cierre duplicado, 422 en
cuadre no exacto (shape exacto — ver sección 13, verificación técnica).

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

## 12. Decisiones pendientes del Product Owner (solo las que realmente
necesito)

**Única decisión real de negocio/UX que queda abierta:** ¿dónde vive la
pantalla de gestión de cajas (`cash_registers` CRUD, sección 7.2) en la
navegación — dentro del modo POS (junto a "Caja"), o en el panel
administrativo del Módulo 01 (junto a Locales/Medios de pago, que ya
siguen ese patrón de configuración)? Ambas son razonables: es
configuración de baja frecuencia (favorece Módulo 01) pero conceptualmente
pertenece a Caja (favorece modo POS). Recomiendo el panel administrativo
del Módulo 01, mismo criterio que ya aplica a `payment_methods`/
`pos_terminals` — no invento una tercera ubicación de navegación.

Ninguna otra decisión de negocio queda abierta — todo lo demás (propina
separada del cuadre, descuentos de solo lectura, historial simple, sin
cajas por defecto) ya viene resuelto por el ajuste de backend que
describiste.

---

## 13. Verificación técnica — NO decisión de producto (para mandar a
Codex antes de autorizar)

1. **¿Dónde se envía la propina?** ¿`POST /orders/{id}/payments` acepta
   un campo de propina en el mismo body del pago, o existe un mecanismo
   separado? Sin esto no se puede construir el panel de cobro (sección
   7.3) con certeza.
2. **Shape exacto del 422 de cuadre no exacto** en `POST /orders/{id}/close`
   — ¿informa el saldo pendiente/excedente de forma estructurada, o es
   `{"detail": "texto"}` genérico?
3. **¿La propina se puede visualizar por pago/medio de pago?** (lo pediste
   explícitamente como "cuando el backend lo permita") — confirmar si
   `PaymentResponse` incluye un campo de propina por pago, o si
   `propina_total` es exclusivamente agregado a nivel de orden.
4. **Contenido exacto de `GET /cash-sessions/{id}/payments` y
   `/movements`** — confirmar los campos reales de cada uno para tipar el
   cliente API sin adivinar.
5. **Campos reales del CRUD de `cash_registers`** (nombre, ¿algo más?) —
   para el formulario de creación de la sección 7.2.

---

## Resumen de esta entrega

1. **Qué está realmente disponible:** todo el backend de Caja, incluidos
   los 2 endpoints nuevos de desglose y el CRUD completo de cajas — nada
   bloqueante a nivel de arquitectura.
2. **Pantallas propuestas:** apertura de turno (con estado vacío de "sin
   cajas"), gestión de cajas (CRUD), panel de cobro integrado a la orden,
   anulación de pago, movimientos de turno, cierre de turno con desglose,
   historial simple.
3. **Reutiliza de Módulos 01/02:** casi toda la infraestructura — auth,
   permisos, cliente API, componentes base, `OrdenPosPage` extendido (no
   duplicado).
4. **Componentes nuevos:** `CashSessionContext`, CRUD de cajas,
   `PaymentPanel`, `CashSessionSummary`.
5. **Gaps:** ninguno bloqueante de arquitectura — los 5 puntos de la
   sección 13 son de verificación de contrato, no de diseño.
6. **Decisión que necesito de vos:** una sola (sección 12) — dónde vive
   la navegación del CRUD de cajas.
7. **Verificación técnica pendiente:** los 5 puntos de la sección 13,
   ninguno requiere otra ronda de auditoría — se resuelven con un solo
   prompt de verificación a Codex.
8. **¿Queda listo para autorizar a Codex una vez resuelto esto?** Sí —
   con tu respuesta a la sección 12 y la verificación de la sección 13,
   este documento pasa a Code-Ready sin necesidad de una tercera ronda.
