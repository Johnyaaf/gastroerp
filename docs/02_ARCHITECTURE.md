# GastroERP — Arquitectura

**Versión:** 0.6 — corregida convención real de testing (capa application nunca tuvo mocks)
**Depende de:** 01_PRODUCT_REQUIREMENTS.md v0.2

---

## 1. Decisiones estructurales — explicadas antes de implementar

Cada decisión de esta sección incluye ventajas, desventajas y consecuencias
futuras, tal como pediste. Ninguna se da por definitiva sin tu validación.

### 1.1 Multi-tenancy: ¿schema por tenant o esquema compartido con `tenant_id` + RLS?

Esta es la decisión más importante de toda la arquitectura, porque es la más
cara de revertir después.

**Opción A — Un schema PostgreSQL por tenant** (empresa/restaurante).
- Ventajas: aislamiento fuerte y simple de razonar; un bug de "olvidé el WHERE
  tenant_id" no puede filtrar datos entre restaurantes; migraciones y backups
  por tenant son triviales de aislar.
- Desventajas: cada schema nuevo agrega metadata a los catálogos internos de
  PostgreSQL (`pg_catalog`); con miles de tenants esto degrada el rendimiento
  del catálogo y complica el pool de conexiones (cada schema activo puede
  requerir su propio contexto de conexión); los jobs en background (ej.
  recalcular costos, cerrar turnos automáticamente) deben iterar
  explícitamente sobre cada schema, lo cual es fácil de olvidar y es la causa
  más común de retrabajo al escalar.
- Consecuencia futura: funciona muy bien para decenas o baja centena de
  tenants. Para un producto SaaS que aspire a cientos o miles de restaurantes,
  la literatura técnica actual (2026) es consistente en que este patrón se
  vuelve el cuello de botella operativo, no técnico en el sentido de "no
  funciona", sino en el sentido de "cada feature nueva cuesta más construirla
  correctamente".

**Opción B — Un solo schema compartido, con `tenant_id` en cada tabla +
PostgreSQL Row-Level Security (RLS) como red de seguridad.**
- Ventajas: es el punto de partida recomendado por la mayoría de las guías
  técnicas actuales para SaaS B2B; una sola migración aplica a todos los
  tenants; no hay problema de bloat de catálogo ni de límite de conexiones;
  RLS agrega una capa de seguridad a nivel de base de datos que protege incluso
  si un desarrollador olvida filtrar por tenant en el código de aplicación.
- Desventajas: requiere disciplina: **todas** las queries, jobs en background,
  claves de caché y tests deben ser conscientes del tenant desde el día uno,
  o se corre el riesgo real de fuga de datos entre restaurantes; el riesgo no
  se anuncia solo — puede pasar desapercibido semanas si no hay tests de
  aislamiento entre tenants en el pipeline de CI.
- Consecuencia futura: escala a miles de tenants sin cambio de arquitectura;
  para un cliente enterprise que exija aislamiento físico total, se puede
  migrar selectivamente ese tenant a base de datos propia (patrón híbrido),
  sin rediseñar el resto del sistema.

**Recomendación para GastroERP (a validar contigo):** Opción B — esquema
compartido con `tenant_id` obligatorio + RLS como red de seguridad —,
por dos motivos concretos a tu contexto:

1. El MVP opera con **un solo tenant real**. No hay presión de aislamiento
   físico hoy. Lo que sí hay es la necesidad de que, cuando el producto se
   abra a más restaurantes, escalar no implique reescribir el modelo de datos.
2. A diferencia de VANTIS ERP (que ya usa schema-por-tenant y es una decisión
   tomada y en producción, y que este chat no debe tocar), GastroERP es un
   proyecto nuevo sin ese compromiso previo, así que puede partir directamente
   con el patrón que mejor escala a largo plazo.

Esto implica una regla de desarrollo no negociable desde la Fase 2: **ninguna
query, ningún job, ninguna prueba se escribe sin tenant_id explícito**, y se
agregan tests de aislamiento entre tenants a la suite de CI desde que exista
el segundo tenant de prueba (no hace falta desde el primer día, pero sí antes
de aceptar el segundo restaurante real).

### 1.2 Estilo arquitectónico interno: capas (domain / application / infrastructure / api)

Se adopta un enfoque tipo arquitectura hexagonal / clean architecture,
simplificado para no sobre-ingenierizar un equipo de una sola persona con
asistencia de IA:

```
gastroerp/
  domain/            # Entidades y reglas de negocio puras. Sin dependencias externas.
    products/
    recipes/
    inventory/
    sales/
    cash/
    purchases/
    ...
  application/        # Casos de uso (orquestan domain, sin saber de FastAPI ni SQL).
    products/
    recipes/
    inventory/
    ...
  infrastructure/      # Implementación concreta: SQLAlchemy, WebSockets, proveedor DTE.
    db/
    websockets/
    fiscal_provider/
  api/                 # Endpoints FastAPI. Solo traduce HTTP <-> casos de uso.
    v1/
      products.py
      pos.py
      inventory.py
      ...
  core/                # Config, seguridad, tenant middleware, auditoría transversal.
```

Regla dura: los endpoints en `api/` **no** contienen lógica de negocio ni
queries SQL directas. Solo reciben el request, resuelven el tenant/usuario
autenticado, llaman a un caso de uso en `application/`, y devuelven la
respuesta. Esto es lo que evita el problema típico de "lógica de negocio
esparcida por todos lados" que hace insostenible un ERP a mediano plazo.

**Ventaja:** cada capa se testea de forma aislada (domain sin BD, application
con mocks de infraestructura, api con cliente HTTP de FastAPI).
**Desventaja:** más archivos y más disciplina que meter todo en el endpoint;
para un equipo de una persona esto puede sentirse "lento" al principio.
**Mitigación:** se acepta ese costo porque el objetivo explícito es
mantenibilidad y calidad sobre velocidad, como definiste en tus reglas.

### 1.3 Módulo Fiscal — degradado a FUTURE_FEATURE tras decisión oficial

**Actualizado tras revisión de Fase 0:** GastroERP no emite DTE en el MVP, ni
propio ni vía proveedor externo (ver 01_PRODUCT_REQUIREMENTS §5.10). El
diseño del adaptador `FiscalProvider` que se describía aquí queda
**congelado como idea documentada**, sin trabajo de diseño activo ni
andamiaje de código en esta etapa — construirlo ahora sería sobre-ingeniería
para una necesidad que no existe todavía en el MVP. Lo único que se mantiene
como restricción de diseño real: `payments` (ver 03_DATABASE.md) guarda los
datos de cobro externo (terminal, número de operación, referencia) de forma
que, si en el futuro se decide emitir DTE, esos datos ya existen y no hay que
rediseñar el modelo de ventas para obtenerlos.

### 1.4 Inventario como registro de movimientos append-only

Consecuencia directa de la regla de negocio de tu prompt original (sección 7):
nunca se hace `UPDATE stock = stock + cantidad` directo. El diseño técnico es:
- Tabla `inventory_movements` es **insert-only** (nunca se actualiza ni borra
  un movimiento ya insertado; una corrección se hace con un movimiento de
  reversa que referencia al original).
- El stock actual se calcula como una vista materializada o un campo
  desnormalizado `stock_actual` en la tabla de insumos, que se actualiza
  **dentro de la misma transacción** que inserta el movimiento — nunca por un
  proceso separado que pueda desincronizarse.
- Ventaja: trazabilidad completa y auditoría gratis (el historial de
  movimientos ES la auditoría de inventario).
- Desventaja: requiere disciplina transaccional estricta (todo movimiento +
  actualización de stock va en una sola transacción de base de datos, con
  bloqueo a nivel de fila del insumo para evitar condiciones de carrera en
  hora punta con varios garzones vendiendo el mismo insumo simultáneamente).

### 1.5 Tiempo real: WebSockets

Canales separados por local y por rol funcional, no un único canal global:
- `ws/local/{local_id}/cocina` — nuevas comandas y cambios de estado para KDS.
- `ws/local/{local_id}/mesas` — estado de mesas para garzones.
- `ws/local/{local_id}/caja` — eventos de caja para supervisión.

Esto evita que cada cliente reciba y filtre eventos irrelevantes, y facilita
escalar horizontalmente el servicio de WebSockets por local en el futuro SaaS.

### 1.6 Auditoría

Tabla `audit_logs` transversal (no una tabla de auditoría por módulo), con
`company_id, usuario_id, fecha, accion, modulo, entidad, entidad_id,
valor_anterior (JSONB), valor_nuevo (JSONB), ip, request_id`. Se implementa
como un decorador/middleware de aplicación en la capa `application/`, no como
trigger de base de datos, para poder registrar también el "por qué" (motivo)
que un trigger SQL no puede capturar fácilmente desde el contexto de negocio.
**Regla explícita (auditoría Code-Ready):** `password_hash` y cualquier
secreto o token nunca se incluyen en `valor_anterior`/`valor_nuevo`, aunque la
entidad completa se haya modificado — se excluyen explícitamente del snapshot
antes de auditar.

**Corregido en auditoría Code-Ready — mecanismo real de desactivación:** el
texto anterior de esta sección prometía columnas `eliminado_en/eliminado_por`
que **ninguna tabla real llegó a implementar**. El mecanismo real, ya
consistente en 03_DATABASE.md, es:
- Entidades maestras (empresa, local, usuario, categoría, producto, mesa,
  estación, medio de pago, etc.): campo `activo BOOLEAN`. Desactivar es
  `activo = false`; no existe columna `deleted_at` en estas tablas.
- Entidades transaccionales con su propio ciclo de vida (ej. `orders`): campos
  de estado específicos del dominio (`anulada_en`, `anulada_por`,
  `motivo_anulacion`), no un campo genérico de borrado.
- `inventory_movements`: insert-only, sin ningún concepto de borrado ni
  desactivación — una corrección es un movimiento nuevo de reversa.
- `recipes`: versionado (`vigente_desde`/`vigente_hasta`), no borrado.
- No existe una columna `deleted_at` genérica en ningún lugar del esquema.
  Si en el futuro una entidad concreta la necesita, se agrega explícitamente
  a esa tabla, no se asume como convención transversal.

### 1.7 Offline / resiliencia del POS (pendiente de tu validación)

Basado en el hallazgo 1.2.1: se documenta como decisión pendiente, no se
implementa en el MVP salvo que la definas como crítica. Opciones a evaluar
cuando corresponda:
- **Mínimo viable:** el frontend detecta pérdida de conexión y bloquea
  nuevas comandas con mensaje claro, evitando el peor escenario (venta
  "fantasma" que nunca llegó al servidor).
- **Resiliencia media:** cola local de pedidos en el navegador/dispositivo
  con reintento automático al reconectar (sin edición de esos pedidos
  mientras están en cola).
- **Offline-first completo:** sincronización bidireccional con resolución de
  conflictos — complejidad alta, se recomienda dejar como `FUTURE_FEATURE`
  salvo que la conectividad del local real sea un problema conocido.

---

## 2. Stack tecnológico

Se mantiene el stack que propusiste, sin cambios, porque no hay una razón
técnica que lo contradiga a la luz de la investigación:

- Backend: Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async) + Alembic.
- Base de datos: PostgreSQL 17.
- Frontend: React + TypeScript + Vite.
- Tiempo real: WebSockets nativos de FastAPI (sin dependencia externa como
  Socket.IO, para mantener el stack simple mientras el volumen no lo justifique).
- Infraestructura: **sin Docker** (decisión confirmada tras cierre de Fase 0,
  igual que en VANTIS: entorno sin virtualización disponible). PostgreSQL 17
  se instala directo en el sistema operativo. Se elimina Docker Compose del
  plan de despliegue de la Fase 14; se documentará en su momento el
  procedimiento de arranque local (equivalente a `pg_ctl.exe start` que ya
  usas en VANTIS) y el comando de arranque de Uvicorn.
- Testing: Pytest (backend), Vitest/React Testing Library (frontend), tests de
  integración de API con base de datos de test aislada por corrida (un
  esquema o base de datos de test separada de la de desarrollo, dado que no
  hay contenedores desechables disponibles para aislar tests).

---

## 3. Seguridad

- JWT (access token) con claims: `sub (user_id), email, company_id, location_ids
  (array), role_id`. **Corregido en auditoría de clientes móviles:** el diseño
  anterior incluía `permissions (array de códigos)` embebido en el token. Se
  saca por dos razones concretas: (1) con el catálogo de permisos creciendo a
  medida que se agreguen módulos, ese array crece en cada request — malo para
  redes Wi-Fi de restaurante y teléfonos económicos (punto 15 de la auditoría
  de clientes móviles); (2) si un ADMIN edita la matriz de permisos de un rol
  (pantalla D.5), los tokens ya emitidos con el array viejo seguirían operando
  con permisos obsoletos hasta su expiración — un bug de consistencia real, no
  solo de tamaño. La verificación de permisos se resuelve en `application/` en
  cada request, consultando `role_permissions` a partir del `role_id` del
  JWT (cacheable en memoria de proceso con TTL corto si el volumen lo
  justifica más adelante — no se implementa cache todavía, no hace falta con
  un restaurante).
- **Aislamiento multi-tenant obligatorio (nuevo, auditoría Code-Ready):** todo
  caso de uso en `application/` recibe `company_id` como parámetro obligatorio
  (extraído del JWT, nunca del body/query del request) y lo aplica como filtro
  explícito en cada query. Si un recurso solicitado pertenece a otra empresa,
  la respuesta es **404**, nunca 403 — un 403 confirma que el recurso existe en
  otro tenant, lo cual ya es una fuga de información.
- **Autorización por local (nueva, cierre de decisiones P.3/P.5):** además del
  filtro por `company_id`, todo caso de uso sobre un recurso con `location_id`
  (locations, tables, kitchen_stations, payment_methods, pos_terminals, y la
  gestión de usuarios de un local) valida que el usuario autenticado esté
  autorizado en ese local vía `user_locations` — excepto ADMIN, que por diseño
  de rol tiene acceso a todos los locales de su empresa sin depender de filas
  en `user_locations`. Esta verificación vive en `application/`, nunca
  solamente en el frontend. Un usuario sin autorización en el local solicitado
  recibe 404, con la misma lógica de no confirmar existencia que la regla de
  aislamiento por empresa.
- **RBAC y multi-tenancy (corrección de diseño, ver 03_DATABASE.md §2):** la
  tabla `roles` pasa a tener `company_id FK` — cada empresa tiene su propia
  copia de los 6 roles del sistema. Esto corrige un problema real encontrado en
  la auditoría: con `roles` global (sin `company_id`), el ADMIN de una empresa
  editando la matriz de permisos de GERENTE modificaría ese rol para **todas**
  las empresas del sistema. `permissions` (el catálogo de capacidades del
  sistema, ej. `products.create`) sí permanece global, porque representa
  funcionalidad fija del código, no configuración de negocio.
- El rol ADMIN nunca es editable (regla de producto, 04_MODULE_01_SPEC §D.5),
  pero esto **no es un bypass hardcodeado** en el código de autorización: en el
  seed de cada empresa, el rol ADMIN recibe todos los permisos existentes vía
  filas reales en `role_permissions`. Lo único hardcodeado es el rechazo del
  endpoint `PATCH /roles/{id}/permissions` cuando el rol es ADMIN — la
  verificación de permisos en sí sigue pasando siempre por la tabla, nunca por
  un `if rol == "ADMIN": permitir todo` disperso en otros endpoints.
- **Regla de sincronización a futuro (nueva, cierre P.3/P.5):** cuando un
  módulo posterior (POS, Caja, Cocina/KDS, Inventario, etc.) agregue códigos
  de permiso nuevos a la tabla global `permissions`, la migración de ese
  módulo debe incluir un paso que inserte, para **cada empresa existente**,
  una fila en `role_permissions` otorgando ese permiso nuevo al rol ADMIN de
  esa empresa. Así ADMIN conserva "todos los permisos" como invariante real
  en la base de datos, no como lógica especial en el código.
- Hashing de contraseñas: bcrypt.
- Rate limiting básico en endpoints de autenticación.
- Todas las acciones sensibles (sección 6 de 01_PRODUCT_REQUIREMENTS) pasan
  por verificación de permiso explícita en `application/`, no solo en el
  frontend.

### 3.1 Sesión, expiración y revocación (nuevo, auditoría Code-Ready)

Esto no estaba definido y era exactamente el tipo de comportamiento que Codex
tendría que haber adivinado:

- **Access token:** JWT, expira en 60 minutos (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`,
  ya definido en `core/config.py`). Se valida `users.activo = true` en el
  momento de emitirlo (login o refresh), **no en cada request** — verificar en
  cada request requeriría una consulta a base de datos por petición, lo cual
  se descarta para el MVP por costo/beneficio.
- **Consecuencia aceptada explícitamente (no oculta):** si un ADMIN desactiva
  a un usuario, ese usuario conserva acceso con su access token vigente hasta
  un máximo de 60 minutos. Es un riesgo aceptado y acotado por el TTL corto,
  no un descuido. `FUTURE_FEATURE`: lista de revocación de tokens si el
  restaurante real reporta que este margen es inaceptable.
- **Refresh token:** JWT separado, con claim `type: refresh`, expira en 7 días.
  Se re-valida `users.activo` al usarlo. No se persiste server-side en el MVP
  (stateless) — la única forma de revocar todos los refresh tokens a la vez es
  rotar `JWT_SECRET_KEY`, lo cual desloguea a todos los usuarios. Aceptable
  para el tamaño de equipo del restaurante real; se documenta como límite
  conocido, no como decisión ideal.

---

## 4. Testing

**Corregido tras verificación real durante el Módulo 02 Incremento 2:** el
texto anterior de esta sección describía una capa "Application" con
infraestructura mockeada que **nunca llegó a construirse** en el Módulo
01 (`tests/application/` no tenía un solo test hasta que el Módulo 02 lo
introdujo). No era una convención abandonada — nunca existió en la
práctica. La convención real y consistente, verificada en el código, es
PostgreSQL real en todas las capas:

- Domain: tests unitarios puros (sin BD), cubren reglas de negocio (ej.
  cálculo de costo de receta, cálculo de varianza teórico vs real).
- Application: casos de uso invocados directamente (sin pasar por HTTP),
  contra PostgreSQL real — se distinguen de los tests de API en que no
  atraviesan la capa `api/`, no en que usen mocks.
- API: tests de integración con base de datos de test real, cubren
  contrato HTTP y reglas de tenant/permisos.
- Aislamiento multi-tenant: suite específica que verifica que un tenant nunca
  puede leer ni escribir datos de otro (obligatoria antes de aceptar el
  segundo restaurante, ver 1.1).

---

## 5. Preparación para múltiples tipos de cliente (nueva, auditoría de
clientes móviles — sin construir ningún cliente todavía)

GastroERP debe eventualmente atenderse desde PC administrativo, POS, teléfono
Android del garzón (incluyendo una futura PWA), tablet y pantalla KDS, todos
contra el mismo backend. Esta sección deja registradas las decisiones que
evitan un rediseño cuando eso ocurra, sin implementar ninguno de esos clientes
ahora.

### 5.1 CORS (decisión nueva — no existía ninguna política definida)

El backend debe aceptar peticiones desde orígenes distintos (la futura PWA del
garzón no compartirá origen con el panel administrativo). Decisión: la lista
de orígenes permitidos se configura vía variable de entorno
(`ALLOWED_ORIGINS`, lista separada por comas), nunca wildcard `*` en
producción — un wildcard con credenciales (JWT en headers) es una superficie
de riesgo innecesaria. Se aplica con `CORSMiddleware` de FastAPI cuando se
implemente el primer cliente que lo requiera; queda documentado aquí para que
esa implementación no sea una sorpresa de última hora.

### 5.2 Concurrencia sobre agregados compartidos (generalización de un
principio ya existente, no una funcionalidad nueva)

El principio de bloqueo transaccional que ya existía para `inventory_movements`
(§1.4: `SELECT ... FOR UPDATE` sobre la fila del insumo) se generaliza como
regla de arquitectura, aplicable cuando se construyan los módulos
correspondientes: cualquier escritura sobre un agregado que puede recibir
modificaciones concurrentes desde dispositivos distintos (ej. dos garzones
agregando ítems a la misma `order`, o un cierre de caja mientras se agrega un
pago) debe bloquear la fila del agregado (`SELECT ... FOR UPDATE`) dentro de
la misma transacción, no confiar en que las requests lleguen en orden. Ejemplo
concreto ya anticipable: "abrir" una mesa (`tables.estado: libre → ocupada`)
debe implementarse como un `UPDATE ... WHERE estado = 'libre'` condicional, de
forma que si dos garzones intentan abrir la misma mesa simultáneamente desde
dos teléfonos, el segundo recibe un error explícito de conflicto en vez de
sobrescribir silenciosamente al primero. No se implementa ahora — no hay
módulo POS todavía — pero queda como regla de diseño obligatoria para cuando
se construya.

### 5.3 Paginación en endpoints de listado (convención, aplica desde el
Módulo 01)

Todo endpoint `GET` que devuelve una colección (`GET /products`,
`GET /categories`, `GET /users`, etc., ya listados en 04_MODULE_01_SPEC §G)
debe soportar `limit`/`offset` con un `limit` por defecto razonable (ej. 50),
desde el Módulo 01 — no se agrega después. Un teléfono Android económico en
Wi-Fi de restaurante no debe recibir un catálogo completo sin paginar en una
sola respuesta. Esto no cambia el alcance del Módulo 01 (los endpoints ya
estaban planeados), solo fija su forma desde el primer momento.

**Excepción formal (nueva, cierre post-Bloque 3 de frontend):**
catálogos de sistema de **cardinalidad fija y pequeña, sembrados por
migración, no editables por el restaurante** — hoy solo `cancellation_reasons`
(4 filas fijas, ver 03_DATABASE.md §7) — quedan exentos de paginar. Paginar
una colección que nunca va a crecer no protege nada; es trabajo sin
beneficio real. Si en el futuro un catálogo de este tipo dejara de ser fijo
(ej. se vuelve editable por el restaurante), pierde la excepción y pasa a
requerir `limit`/`offset` como el resto.

### 5.4 Decisiones ya existentes que resultan compatibles sin cambios
(confirmación, no corrección)

- **Multi-sesión por diseño:** el JWT es stateless y no hay enforcement de
  "una sola sesión activa" en ningún documento. Un mismo usuario puede tener
  tokens válidos simultáneos desde PC, teléfono y tablet sin conflicto. Se
  deja congelado como decisión explícita (ver sección 6) para que Codex no
  agregue lógica de sesión única sin que se pida.
- **Idempotencia ya cubierta:** `client_request_id UUID` en `orders` y
  `order_items` (03_DATABASE.md §4) ya resuelve el caso de un teléfono que
  reintenta el envío de un pedido tras perder la respuesta de red — el
  backend debe devolver el recurso ya creado, no duplicarlo (ya documentado
  en 01_PRODUCT_REQUIREMENTS §1.2.1). Sirve igual para uno o cien teléfonos
  enviando pedidos en paralelo.
- **Offline-first futuro sin rediseño de `orders`/`order_items`:** ambas
  tablas usan UUID como PK (no autoincremental), lo que permite que un
  cliente genere el ID localmente antes de saber si hay conexión — requisito
  técnico base de cualquier sincronización offline-first futura. Ya está así
  en el diseño actual, no requiere cambio.
- **Identificación de dispositivos/sesiones (punto 13):** no existe hoy
  (JWT stateless, sin tabla de sesiones). Confirmado que agregarla más
  adelante (ej. tabla `refresh_tokens` o `sessions` para poder revocar un
  dispositivo específico) es un cambio **aditivo** — una tabla nueva y un
  ajuste al flujo de refresh — no un rediseño del núcleo del dominio
  (`orders`, `products`, etc.). No se construye ahora porque no hay necesidad
  real todavía.
- **Tiempo real aditivo (puntos 8 y 9):** los canales WebSocket ya descritos
  en §1.5 son una capa de notificación sobre el mismo modelo REST, no un
  reemplazo. Cambiar de WebSockets a SSE o a polling en el futuro no toca
  `domain/`, `application/` ni el esquema de base de datos — son consumidores
  adicionales de los mismos casos de uso. Confirmado sin cambios.
- **Permisos verificados en backend (punto 14):** ya es una regla dura
  transversal (§3), independiente del tipo de cliente que origine el
  request. Confirmado sin cambios.

---

## 6. Decisiones congeladas para clientes futuros (no contradecir sin
volver a abrir esta sección)

1. Multi-sesión permitida por diseño; no se implementa "sesión única".
2. CORS configurado por whitelist vía variable de entorno, nunca wildcard en
   producción.
3. JWT no embebe permisos, solo `role_id`; los permisos se resuelven server-side
   por request contra `role_permissions`.
4. Todo endpoint de listado del Módulo 01 en adelante soporta `limit`/`offset`.
5. Cualquier escritura concurrente sobre un agregado compartido (mesa, orden,
   caja) usa `SELECT ... FOR UPDATE` o `UPDATE ... WHERE estado = X`
   condicional — nunca "leer, decidir en memoria, escribir" sin bloqueo.
6. `orders`/`order_items` mantienen PK tipo UUID generable por el cliente,
   habilitando offline-first futuro sin migración de esquema.
7. WebSockets/SSE/polling son capas aditivas sobre los mismos casos de uso de
   `application/`, nunca la fuente de verdad de una operación de escritura.

---

## 7. Estado de las decisiones estructurales (Fase 0, referencia histórica)

1. **Multi-tenancy (§1.1):** decisión tomada — esquema compartido con
   `company_id` explícito por tabla. RLS como red de seguridad de base de
   datos sigue siendo deuda técnica explícita, no bloqueante para el Módulo 01
   (un solo tenant real hoy), pero obligatoria antes de aceptar el segundo
   restaurante real.
2. **Offline (§1.7):** resuelto para el MVP — solo detección de desconexión +
   `client_request_id` para idempotencia (ver 03_DATABASE.md `orders` /
   `order_items`). Cola offline completa queda en `FUTURE_FEATURE`.
3. **Docker:** resuelto — sin Docker, PostgreSQL instalado directo en el
   sistema operativo (§2).
4. **Aislamiento de RBAC entre tenants (§3):** resuelto en esta auditoría —
   `roles` pasa a ser `company_id`-scoped (ver 03_DATABASE.md §2).