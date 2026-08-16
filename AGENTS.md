# AGENTS.md — Instrucciones permanentes para agentes de código en este repositorio

Este archivo aplica a todo el repositorio `gastroerp`. Léelo al inicio de
cada sesión y sigue estas reglas sin que se repitan en cada prompt.

## Identidad del proyecto

Este repositorio es **GastroERP**, un ERP/POS gastronómico, completamente
separado de VANTIS ERP (otro proyecto del mismo usuario, en otra carpeta,
otro repo). **Nunca toques, revises, ni menciones VANTIS** — no está en este
repositorio, no es necesario verificarlo, y no debe aparecer en tus informes
de entrega salvo que accidentalmente detectes que una ruta apunta fuera de
`gastroerp/`, en cuyo caso te detienes y preguntas.

## Fuente de verdad

Las decisiones de producto, arquitectura, base de datos y UX ya están
cerradas y documentadas en `docs/`:

- `01_PRODUCT_REQUIREMENTS.md`
- `02_ARCHITECTURE.md`
- `03_DATABASE.md`
- `04_MODULE_01_SPEC.md`
- `05_FRONTEND_MODULE_01_SPEC.md`

No inventes endpoints, permisos, reglas de negocio, ni decisiones de UX que
contradigan estos documentos. Si necesitas un dato que no está documentado,
es una laguna real, no una decisión tuya — repórtala (ver "Regla de
bloqueo" abajo), no la completes por tu cuenta.

## Regla de bloqueo

Si encuentras una contradicción entre código existente, documentación,
arquitectura o un prompt nuevo:
1. No la resuelvas en silencio.
2. Detente.
3. Reporta exactamente: qué contradicción encontraste, qué documentos/
   archivos están involucrados, qué decisión necesitas del Product Owner.
4. Si el ajuste es mecánico y evidente (ej. un nombre de campo
   desactualizado en un comentario), corrígelo y continúa, mencionándolo en
   la entrega. Si afecta una decisión de negocio o de arquitectura ya
   cerrada, siempre te detienes.

## Estándar de validación (ejecutar siempre antes de reportar "terminado",
sin que se te tenga que pedir en cada prompt)

- Backend: `pytest -v` (suite completa, no solo lo nuevo) contra
  PostgreSQL real (`gastroerp_test`); `alembic check` sin drift; el
  servidor arranca (`uvicorn gastroerp.main:gastroerp --reload`) y
  `/api/v1/health` + `/api/v1/health/db` responden OK.
- Frontend: suite de tests completa (Vitest); type-check limpio; build de
  producción exitoso; lint sin errores nuevos.
- Confirmar cero regresiones en ambos — no es opcional, es parte de la
  definición de "terminado" de este proyecto.

## Formato de entrega estándar

Al finalizar cualquier incremento, entrega (sin que se te repita esta
lista en cada prompt):
1. Archivos creados/modificados.
2. Migraciones o cambios de contrato de API, si los hay.
3. Resultado real de los tests (número, no solo "pasaron todos").
4. Comandos usados para validar.
5. Commit(s) creado(s) — uno por incremento, nunca mezclar alcance.
6. Cualquier gap real, contradicción encontrada, o deuda técnica —
   siempre, aunque no bloquee.

No digas "listo" sin haber corrido la validación completa de arriba.

## Alcance y disciplina de incrementos

- Un incremento = un commit, con mensaje claro tipo
  `feat(area): descripcion breve` o `refactor(area): descripcion breve`.
- No construyas nada fuera del alcance explícito del prompt actual, aunque
  la documentación describa funcionalidad futura — eso se autoriza aparte.
- No avances al siguiente incremento sin autorización explícita del
  Product Owner, incluso si el actual salió perfecto.

## Convenciones ya cerradas (no las reabras sin que se te pida)

- JWT no contiene el array de permisos; se resuelven server-side.
- Refresh tokens: opacos, rotables, revocables (tabla `refresh_tokens`).
- Aislamiento por `company_id`: recurso de otra empresa → 404, nunca 403.
- Aislamiento por `location_id` vía `user_locations`.
- `roles` es company-scoped; `permissions` es catálogo global.
- CORS por whitelist de variable de entorno, nunca `*`.
- Sin Docker; PostgreSQL 17 instalado directo en Windows.
- Frontend: React + TypeScript + Vite + Tailwind CSS, sin modo oscuro en
  el MVP, access token en memoria, refresh token en localStorage.
- Todo endpoint de listado soporta `limit`/`offset` desde el Módulo 01.

Si un prompt nuevo contradice explícitamente algo de esta lista, es el
prompt el que tiene la última palabra (el usuario puede cambiar de
decisión), pero primero confirma que es intencional en vez de asumir que
olvidó esta convención.
