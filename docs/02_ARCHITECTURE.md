# GastroERP — Arquitectura

**Versión:** 0.1 — Fase 0
**Depende de:** 01_PRODUCT_REQUIREMENTS.md (validado)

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
`tenant_id, usuario_id, fecha, accion, modulo, entidad, entidad_id,
valor_anterior (JSONB), valor_nuevo (JSONB), ip`. Se implementa como un
decorador/middleware de aplicación en la capa `application/`, no como trigger
de base de datos, para poder registrar también el "por qué" (motivo) que un
trigger SQL no puede capturar fácilmente desde el contexto de negocio.

Combinado con soft delete (`eliminado_en`, `eliminado_por`) en todas las
entidades donde la eliminación física está prohibida por regla de negocio
(ventas, movimientos de inventario, recetas, usuarios).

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

- JWT con claims: `sub, email, tenant_id, local_id(es), rol, permisos`.
- Hashing de contraseñas: bcrypt.
- RBAC con permisos configurables por rol (tabla `permissions` +
  `role_permissions`, no permisos hardcodeados en el código, para que un
  ADMIN pueda ajustar la matriz sin deploy).
- Rate limiting básico en endpoints de autenticación.
- Todas las acciones sensibles (sección 6 de 01_PRODUCT_REQUIREMENTS) pasan
  por verificación de permiso explícita en `application/`, no solo en el
  frontend.

---

## 4. Testing

- Domain: tests unitarios puros (sin BD), cubren reglas de negocio (ej.
  cálculo de costo de receta, cálculo de varianza teórico vs real).
- Application: tests con infraestructura mockeada, cubren orquestación de
  casos de uso (ej. "vender producto con receta genera N movimientos de
  inventario").
- API: tests de integración con base de datos de test real (no mock), cubren
  contrato HTTP y reglas de tenant/permisos.
- Aislamiento multi-tenant: suite específica que verifica que un tenant nunca
  puede leer ni escribir datos de otro (obligatoria antes de aceptar el
  segundo restaurante, ver 1.1).

---

## 5. Próximos pasos

1. Validar la decisión de multi-tenancy (sección 1.1) — es la que más cuesta
   revertir.
2. Validar o ajustar la decisión de offline (sección 1.7).
3. Confirmar disponibilidad de Docker en el entorno real del restaurante.
4. Con estos tres puntos resueltos, se pasa a `03_DATABASE.md` (ya incluido) y
   luego recién se habilita el inicio de Fase 1 ejecutable.
