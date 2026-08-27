# GastroERP — Frontend del Módulo 01 (Especificación)

**Versión:** 0.3 — corregido mecanismo real de visibilidad de navegación (filtrado por ítem, no por grupo), verificado al cerrar Módulo 03
**Depende de:** 01-04 (backend Módulo 01 completo, 114/114 tests, Incrementos
1-3 implementados por Codex).
**Nota de verificación obligatoria antes de implementar (no es un gap de
producto, es control de calidad):** la sección 7 de este documento mapea
pantallas contra los endpoints **especificados** en `04_MODULE_01_SPEC.md §G`.
No tengo la lista final y literal de rutas que Codex efectivamente programó
en los Incrementos 2 y 3. Antes de autorizar la implementación del frontend,
confirma la lista real contra `http://localhost:8000/docs` (OpenAPI). Si algo
difiere de lo mapeado aquí, es una corrección de dato, no una decisión de UX
nueva — se ajusta sin volver a abrir esta especificación.

---

## 1. Arquitectura de navegación

**App shell:** sidebar izquierdo fijo en desktop, colapsable a solo-íconos en
tablet, y convertido en drawer con overlay (hamburger) en teléfono. Topbar
superior con: selector de local (solo si el usuario tiene más de un local
autorizado), nombre + rol del usuario, logout.

**Agrupación del sidebar:**

```
Dashboard
Catálogo
  Categorías
  Productos
  Modificadores
Operación
  Mesas
  Estaciones de cocina
  Medios de pago y terminales
Configuración
  Empresa
  Locales
  Usuarios
  Roles y permisos
  Motivos de cancelación
Perfil (siempre visible, esquina, no en sidebar)
```

**Visibilidad según RBAC — corregido tras verificación real durante el
cierre del Módulo 03:** el texto original de esta sección describía un
mecanismo de "ocultar el grupo completo Configuración", que **nunca se
implementó así**. La implementación real (`Sidebar.tsx`) filtra cada
`NavItem` individualmente por su propio permiso
(`!item.permission || hasAnyPermission(item.permission)`) — no existe
ningún concepto de "grupo" en el código. El resultado práctico coincide
con lo descrito (CAJERO/GARZÓN/COCINA/BODEGA no ven Empresa/Locales/
Usuarios/Roles) simplemente porque ninguno de esos roles tiene los
permisos puntuales de esos 4 ítems — pero es una consecuencia del
filtrado por permiso, no una regla de agrupación. Importante para
módulos futuros: un ítem nuevo dentro de "Configuración" queda visible
para cualquier rol que tenga el permiso específico de ese ítem, aunque
carezca de los otros tres — no hay ocultación en bloque. "Catálogo" y
"Operación" quedan visibles en modo solo-lectura para esos cuatro roles
(pueden necesitar consultar el menú o las mesas configuradas más
adelante). Este es un panel administrativo por ahora;
cuando existan POS/KDS, esos roles tendrán su propia superficie de navegación
separada, no esta.

**Selector de local:** si el usuario tiene 2+ locales autorizados (tabla
`user_locations`), un dropdown en el topbar define el "local activo" — un
contexto de React (`LocationContext`) que filtra automáticamente las
pantallas cuyo recurso es local-scoped (Mesas, Estaciones, Medios de
pago/Terminales, y el listado de Usuarios cuando se filtra por local).
Persistido en `localStorage` para no perderlo al refrescar. Si el usuario
tiene un solo local, no se muestra el selector — se usa ese local sin pedirle
que elija.

---

## 2. Pantallas del Módulo 01

### 2.0 Patrón CRUD estándar (se reutiliza en todos los catálogos simples)

Para no repetir la misma estructura 10 veces, defino una vez el patrón y
luego solo señalo las desviaciones por pantalla:

- **Layout:** `PageHeader` (título + botón primario "Nuevo X" si el rol
  tiene permiso) + `FilterBar` (búsqueda + filtros relevantes) + `DataTable`
  paginado (server-side, `limit`/`offset`).
- **Formulario:** en `Drawer` lateral para catálogos simples (una entidad de
  pocos campos: categoría, estación, medio de pago, terminal) — no
  interrumpe la vista de lista, se cierra y refresca la tabla.
- **Acciones por fila:** Editar (abre el drawer con los datos), Desactivar
  (abre `ConfirmDialog`), Activar si está inactivo (mismo patrón, sin
  confirmación adicional — reactivar no es una acción destructiva).
- **Estados:** loading = skeleton de filas; empty = ilustración simple + CTA
  "Crear el primero"; error = mensaje + botón reintentar.
- **Validaciones:** inline, debajo de cada campo, mapeadas 1:1 desde los
  errores 422 del backend.
- **Responsive:** en teléfono, la tabla se convierte en lista de tarjetas
  (una tarjeta por fila, campos apilados, acciones en un menú "⋮").
- **Permisos:** botón "Nuevo" y acciones de escritura solo visibles/activas
  si `PermissionGuard` confirma el permiso correspondiente; lectura siempre
  disponible para cualquier usuario autenticado y autorizado en la
  empresa/local, según la regla ya establecida en N.1 de 04_MODULE_01_SPEC.

Aplica tal cual a: **Estaciones de cocina, Medios de pago, Terminales POS**.
Con una variación estructural a: **Categorías** (árbol, no tabla plana) y
**Mesas** (detallado en 2.3). **Motivos de cancelación** es de solo lectura
(catálogo de sistema, no editable por el restaurante — ver 03_DATABASE §7 y
04_MODULE_01_SPEC N.2): misma tabla, sin botón "Nuevo" ni acciones de
edición, cualquier rol autenticado la puede ver.

### 2.1 Login

- **Layout:** centrado, sin sidebar (única pantalla sin app shell). Logo +
  formulario (email, contraseña) + botón "Ingresar".
- **Validaciones:** formato de email; contraseña no vacía.
- **Errores:** mensaje genérico "Credenciales inválidas" (nunca distinguir
  si el email existe, coincide con el backend); si el backend responde
  lockout por rate limiting, mensaje "Demasiados intentos, espera unos
  minutos" sin exponer el conteo exacto.
- **Éxito:** redirige a Dashboard (o a la última ruta protegida que el
  usuario intentaba visitar antes de que expirara la sesión, si aplica).
- **No incluye:** selector de empresa (MVP mono-empresa, decisión ya
  cerrada), "recordarme" (no especificado, no se inventa).
- **Responsive:** formulario full-width en teléfono, centrado con ancho
  máximo en desktop/tablet.

**Estrategia de almacenamiento de sesión (nueva, cierre de gap antes de
autorizar el Incremento 1 de frontend — no estaba especificada en ningún
documento anterior):** el access token se guarda en memoria (variable de
JS/estado de `AuthContext`), **no en `localStorage`**, para reducir la
superficie de robo vía XSS. Se pierde naturalmente al refrescar la página —
por eso el refresh token es indispensable para "mantener sesión al
refrescar" (criterio de validación #11 de tu mensaje de autorización): el
refresh token sí se persiste en `localStorage` (justificado porque ya es
opaco, rotable y revocable server-side — si se filtra, se revoca desde el
backend, mitigación real, no solo teórica). Al cargar la app, si hay un
refresh token guardado, se intenta canjear por un access token nuevo antes
de mostrar cualquier pantalla protegida — así "refrescar la página mantiene
la sesión" sin haber dejado el access token expuesto en almacenamiento
persistente. Esta decisión debe quedar documentada en el código (comentario
o README del frontend), no solo implementada implícitamente.

### 2.2 Dashboard

Con Módulo 01 completo pero sin ningún módulo operativo (POS/Caja/Inventario)
todavía, el Dashboard **no tiene datos de negocio que mostrar** — sería
decorativo mostrar gráficos vacíos. Decisión de diseño: Dashboard como
**centro de control de configuración**, no de operación:

- Tarjetas resumen: cantidad de productos activos, categorías, usuarios
  activos, mesas configuradas (conteos simples, un `GET` por catálogo con
  `limit=1` aprovechando el total de la respuesta paginada — o un endpoint
  agregado si existiera, ver GAP en sección 14).
- Checklist de onboarding si la empresa tiene catálogos vacíos: "Crea tu
  primera categoría → Agrega productos → Configura tus mesas → Invita a tu
  equipo" — cada paso enlaza a la pantalla correspondiente, se marca
  completo automáticamente cuando el catálogo deja de estar vacío.
- Info básica de empresa/local activo.
- **No incluye** (fuera de alcance, no inventar): ventas, caja, gráficos de
  rentabilidad — no existen esos datos todavía.

### 2.3 Empresa

- **Layout:** página simple, un formulario único (no hay lista, es un solo
  registro).
- **Campos:** razón social, RUT (validado con dígito verificador en el
  frontend, además de la validación del backend), nombre comercial, estado.
- **Permisos:** ADMIN edita; GERENTE y el resto **no ven este ítem del
  sidebar** (backend ya no da acceso a esta pantalla salvo ADMIN).
- **Estados:** loading al cargar el único registro; error con reintento.
- **Confirmación:** guardar cambios sin modal de confirmación (no es una
  acción destructiva), toast de éxito al guardar.

### 2.4 Locales

- **Patrón:** lista + drawer de creación/edición (variación del patrón
  estándar 2.0, con un campo extra: no se puede desactivar si es el único
  local activo de la empresa — el frontend debe deshabilitar esa acción con
  un tooltip explicativo en vez de dejar que el usuario choque con el error
  del backend).
- **Permisos:** ADMIN crea/edita/desactiva. GERENTE ve **solo los locales
  que tiene autorizados** (no todos los de la empresa), sin acciones de
  escritura.
- **Campos:** nombre, dirección, moneda, zona horaria, estado.

### 2.5 Usuarios

- **Layout:** `DataTable` con filtros por rol, estado y local. Formulario en
  página completa (no drawer): tiene demasiados campos relacionados
  (roles, locales autorizados) para un drawer angosto.
- **Campos:** nombre, email, contraseña (solo en creación), roles (multi-
  select), locales autorizados (multi-select con checkboxes).
- **Regla de UI crítica (deriva de reglas de negocio ya cerradas):** si
  quien edita es GERENTE, el multi-select de "locales autorizados" **solo
  muestra como opciones marcables los locales que el propio GERENTE tiene
  autorizados** — el resto ni siquiera aparece en la lista, no se muestra
  deshabilitado, para no sugerir una opción que de todos modos el backend
  rechazaría. El selector de roles **oculta la opción ADMIN** cuando quien
  edita es GERENTE (misma lógica).
- **Acciones:** Editar, Desactivar (confirm), Resetear contraseña (acción
  separada con su propio `ConfirmDialog`, no un campo editable de contraseña
  en el formulario de edición — coincide con que el backend expone un
  endpoint dedicado, no un PATCH de contraseña).
- **Validaciones:** al menos un rol, al menos un local — bloqueando el envío
  del formulario antes de llamar al backend, con el mismo mensaje que ya
  usa el backend.

### 2.6 Roles y permisos

- **Layout:** lista de los 6 roles (tarjetas o tabla simple, sin
  paginación — son siempre 6). Al seleccionar un rol, se abre un panel/página
  con la matriz de permisos: checkboxes agrupados por entidad (Usuarios,
  Locales, Categorías, Productos, etc.), usando los 22 códigos cerrados de
  `04_MODULE_01_SPEC.md §N.1`.
- **ADMIN:** se muestra con **todos los checkboxes marcados y deshabilitados**,
  con una nota "ADMIN siempre tiene todos los permisos, no editable" — nunca
  se intenta enviar un PATCH sobre este rol.
- **Permisos de pantalla:** GERENTE ve la lista y puede abrir el detalle de
  cualquier rol (lectura, para saber qué puede hacer al asignar roles a
  usuarios — decisión ya aceptada), pero los checkboxes quedan
  deshabilitados y sin botón "Guardar" visible. Solo ADMIN edita.
- **Confirmación:** guardar cambios de permisos SIEMPRE pasa por
  `ConfirmDialog` ("¿Confirmas cambiar los permisos del rol GERENTE? Afecta
  a todos los usuarios con este rol.") — es una acción de alto impacto, no
  un guardado silencioso.
- **Feedback:** dado que los permisos se resuelven server-side sin
  necesidad de reloguearse (ya validado por Codex en el test crítico de RBAC),
  el toast de éxito puede decir explícitamente "Los cambios aplican de
  inmediato a los usuarios con este rol, incluso si ya tienen sesión
  iniciada" — es información genuinamente útil para el ADMIN.

### 2.7 Categorías

- **Layout:** árbol expandible/colapsable (no tabla plana) — refleja
  `parent_id` de forma directa; una tabla plana con indentación es una
  alternativa más simple si el árbol interactivo resulta costoso de
  construir, ambas opciones son válidas, prioriza la que Codex pueda
  entregar de forma más robusta.
- **Acciones por nodo:** "+" para agregar subcategoría, editar, desactivar.
- **Regla de UI que evita un error frustrante:** antes de permitir
  desactivar, si la categoría tiene subcategorías o productos activos, el
  frontend debe intentar la operación igual (el backend es la autoridad) y
  mostrar el error específico que ya devuelve el backend (incluye el
  listado de productos/subcategorías afectados, según 04_MODULE_01_SPEC) en
  un modal legible, no como un toast genérico de error.
- **Orden de despliegue:** campo numérico editable inline en el MVP; drag-and-
  drop se difiere (sección 14.B).

### 2.8 Productos — profundidad especial (pedida explícitamente)

**Decisión de layout: página completa, no modal ni drawer.** Justificación:
un producto conecta información base + variantes + modificadores +
disponibilidad + estación + (a futuro) receta — es demasiada superficie para
un modal sin que se sienta comprimido, y en tablet/teléfono un modal grande
es peor experiencia que una página dedicada con back button. Un drawer
tampoco alcanza porque las variantes y modificadores necesitan su propio
espacio de tabla, no caben cómodos en un panel angosto.

**Estructura de la página de producto:** tabs horizontales dentro de la
página (no wizard de pasos — un producto simple sin variantes ni
modificadores debe poder crearse sin pasar por pantallas intermedias
innecesarias):

```
[General] [Variantes] [Modificadores] [Receta (deshabilitado, futuro)]
```

- **Tab General:** nombre, SKU, categoría, precio de venta, estación de
  cocina (o toggle "no requiere preparación" que oculta el campo), toggle
  disponible/no disponible, estado activo/inactivo.
- **Tab Variantes:** tabla simple (nombre, precio override, SKU, estación
  override) con creación/edición en un **drawer pequeño** — a diferencia de
  la página completa del producto, una variante SÍ cabe cómoda en un drawer
  porque tiene pocos campos.
- **Tab Modificadores:** **no crea modificadores aquí** — muestra los grupos
  de modificadores ya existentes de la empresa como checkboxes para
  asociarlos a este producto (`product_modifiers`). Si el usuario necesita
  un grupo nuevo, un enlace lleva a la pantalla dedicada "Modificadores"
  (2.9). Esta separación es deliberada: los grupos de modificadores son
  reutilizables entre productos (ej. "Extras" se usa en 20 platos distintos),
  así que definirlos dentro de la página de cada producto llevaría a
  duplicación — se define una vez, se asocia muchas veces.
- **Tab Receta:** deshabilitado con tooltip "Disponible cuando se
  implemente el Módulo de Recetas" — visible para dejar clara la
  arquitectura futura del producto, sin prometer una función que no existe.

**Lista de productos (antes de entrar al detalle):** `DataTable` con filtros
por categoría, estación, disponibilidad y estado; búsqueda por nombre/SKU con
debounce. **Acción rápida en la fila: toggle de disponible/no disponible
inline**, sin abrir la página completa — coincide con la decisión ya tomada
de que alternar disponibilidad es una acción operativa de alta frecuencia que
no genera auditoría (04_MODULE_01_SPEC §J); el toggle debe ser optimista
(cambia visualmente al instante, revierte si el backend falla) para sentirse
rápido.

### 2.9 Grupos de modificadores y Modificadores

- **Layout:** lista de grupos (`nombre`, tipo de selección, obligatorio) con
  acordeón o expansión por fila para ver/editar los modificadores dentro de
  cada grupo.
- **Creación de grupo:** modal (no drawer ni página — es una entidad
  pequeña y autocontenida): nombre, tipo de selección (radio visual
  única/múltiple), toggle obligatorio, min/max (min/max solo editable si
  aplica según el tipo — si es única, max queda fijo en 1 y no editable,
  reflejando la validación ya existente del backend).
- **Modificadores dentro del grupo:** fila agregable inline dentro del
  acordeón (nombre, precio adicional, ingrediente asociado — este último
  campo puede quedar deshabilitado/oculto en el Módulo 01 si el catálogo de
  ingredientes no existe todavía; ver GAP en sección 14).

### 2.10 Estaciones de cocina, Medios de pago, Terminales POS

Siguen el patrón estándar 2.0 sin variaciones relevantes. Terminales
requiere seleccionar el local al que pertenece (respeta el `LocationContext`
activo como valor por defecto del formulario, editable).

### 2.11 Mesas

- **MVP de esta especificación: lista/tabla, no editor visual de plano.**
  Un editor de plano con drag-and-drop de posición X/Y es valioso, pero
  tiene más sentido construirlo junto con el módulo POS (donde el estado de
  la mesa — libre/ocupada — se vuelve información viva). Ahora mismo `estado`
  ni siquiera lo controla esta pantalla (pertenece al POS). Se difiere
  explícitamente (sección 14.B), no se construye a medias.
- **Formulario (drawer):** número, nombre, zona, capacidad, posición X/Y
  como campos numéricos simples (no canvas interactivo todavía).
- **Tabla:** número, nombre, zona, capacidad, estado (mostrado solo como
  información de solo lectura, "libre" por defecto ya que no hay POS).

---

## 3. UX de Productos

Cubierta en detalle en 2.8. Resumen de la decisión y su justificación:
página completa con tabs (General/Variantes/Modificadores/Receta-futuro),
variantes en drawer secundario, modificadores gestionados como catálogo
separado y solo asociados desde el producto, toggle de disponibilidad
inline y optimista en la lista.

---

## 4. Responsive

- **Desktop (≥1280px):** sidebar expandido con texto, tablas completas,
  formularios en modal/drawer/página según lo definido por pantalla.
- **Tablet (768–1279px):** sidebar colapsado a solo íconos (expandible con
  un tap), tablas ocultan columnas secundarias (se ven en el detalle),
  objetivos táctiles ≥44px, drawers ocupan un porcentaje mayor del ancho
  de pantalla.
- **Teléfono (<768px):** sidebar se convierte en drawer con overlay
  (hamburger en el topbar), toda tabla se convierte en lista de tarjetas
  apiladas, formularios siempre a pantalla completa (nunca modal pequeño),
  acciones secundarias colapsadas en un menú "⋮" por tarjeta.

**Preparación explícita para clientes móviles operativos futuros (garzón,
POS, KDS) — decisiones que ya evitan retrabajo, sin construir esas
funciones ahora:**
- El mismo cliente API/autenticación (interceptor de refresh, manejo de
  401/403/404) que se construye para este panel administrativo es
  exactamente el que usará la futura PWA del garzón — no hay dos
  implementaciones de auth.
- `LocationContext` ("local activo") ya modela el concepto que un POS móvil
  necesitará igual para saber en qué local está operando el dispositivo.
- El patrón de tabla→tarjetas en teléfono es el mismo patrón visual que
  usará una futura vista de mesas táctil para el garzón.
- Los objetivos táctiles ≥44px definidos desde ahora son un requisito real
  de un POS usado con las manos ocupadas en un restaurante, no un capricho
  de accesibilidad temprana.

---

## 5. Design system

Operacional, no decorativo: prioriza legibilidad y densidad de información
sobre estética. Recomiendo **Tailwind CSS** como librería de estilos —
utility-first, coherente con el sistema de espaciado de abajo, y de rápida
implementación para un panel administrativo — pero es una recomendación
técnica, no una decisión de negocio (marcada en sección 14.D si prefieres
otra opción).

- **Color:** paleta neutra (grises) como base + un color primario/acento
  (el color de marca del restaurante no está definido todavía — token
  configurable, no hardcodear un color específico; ver 14.D). Colores
  semánticos fijos: éxito (verde), advertencia (ámbar), peligro (rojo),
  información (azul).
- **Tipografía:** Inter o system font stack, alta legibilidad en tablas
  densas. Base 14px en desktop/tablet, subiendo a 16px en teléfono
  (mejora accesibilidad táctil y evita zoom automático de iOS en inputs).
- **Espaciado:** escala de 4px (4/8/12/16/24/32/48), consistente con
  Tailwind por defecto.
- **Botones:** primary, secondary, danger (para desactivar/eliminar),
  ghost (acciones terciarias); tamaños sm/md/lg; siempre con estado
  loading (spinner inline, deshabilitado durante el request).
- **Inputs:** text, select, multi-select (checkboxes o tag-input),
  switch (para toggles de disponible/activo), date — todos con label
  visible (nunca solo placeholder) y mensaje de error debajo.
- **Tablas:** `DataTable` estándar con encabezado sticky, paginación al
  pie, ordenamiento por columna cuando aplique.
- **Badges:** estado (activo/inactivo en gris/verde, disponible/no
  disponible en verde/ámbar) — colores semánticos consistentes en toda la
  app, nunca un badge de color distinto para el mismo significado en dos
  pantallas.
- **Modales:** para entidades pequeñas y autocontenidas (grupos de
  modificadores).
- **Drawers:** para formularios secundarios que no ameritan página propia
  (categorías simples, catálogos del patrón 2.0, variantes de producto).
- **Tabs:** horizontales, para la página de Producto.
- **Alerts:** banners inline para mensajes persistentes (ej. "sin conexión
  con el servidor").
- **Toast:** notificaciones flotantes para confirmaciones puntuales de
  acción (guardado, error transitorio), auto-desaparecen.
- **Iconografía:** `lucide-react` (ya disponible en el stack de
  herramientas del proyecto, cobertura amplia de íconos operacionales).
- **Breakpoints:** `sm 640px, md 768px, lg 1024px, xl 1280px` — estándar de
  Tailwind, sin inventar breakpoints propios.

---

## 6. Componentes reutilizables

`DataTable` (paginación server-side, columnas responsive), `Pagination`,
`SearchInput` (debounced), `FilterBar`, `Modal`, `Drawer`, `ConfirmDialog`,
`FormField` (label + input + error consistente), `Toast`/`ToastProvider`,
`LoadingState` (skeleton), `EmptyState`, `ErrorState` (con reintento),
`PermissionGuard` (oculta/deshabilita hijos según los permisos efectivos del
usuario actual — depende del GAP de API descrito en 14.C), `LocationSelector`,
`LocationContext` (provider), `StatusBadge`, `InlineToggle` (para
disponible/activo con optimismo), `Breadcrumbs`, `PageHeader` (título +
acción primaria, consistente en todas las pantallas), `Tree` (para
categorías jerárquicas), `PermissionCheckbox` (para la matriz de permisos de
roles, con estado deshabilitado nativo cuando el rol es ADMIN).

---

## 7. Frontend → API

Mapeo según lo **especificado** en `04_MODULE_01_SPEC.md §G` — ver nota de
verificación obligatoria al inicio de este documento.

| Pantalla | Endpoints |
|---|---|
| Login | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout` |
| Empresa | `GET /company`, `PATCH /company` |
| Locales | `GET/POST /locations`, `PATCH /locations/{id}`, `POST /locations/{id}/deactivate` |
| Usuarios | `GET/POST /users`, `GET/PATCH /users/{id}`, `POST /users/{id}/deactivate`, `POST /users/{id}/reset-password`, `PUT /users/{id}/locations` |
| Roles y permisos | `GET /roles`, `GET/PATCH /roles/{id}/permissions` |
| Categorías | `GET/POST /categories`, `PATCH /categories/{id}`, `POST /categories/{id}/deactivate` |
| Productos | `GET/POST /products`, `GET/PATCH /products/{id}`, `POST /products/{id}/activate`, `POST /products/{id}/deactivate`, `POST /products/{id}/toggle-availability` |
| Variantes | `POST/PATCH/DELETE /products/{id}/variants[/{variant_id}]` |
| Modificadores | `GET/POST /modifier-groups`, `PATCH /modifier-groups/{id}`, `POST/PATCH /modifier-groups/{id}/modifiers[/{modifier_id}]` |
| Mesas | `GET/POST /tables`, `PATCH /tables/{id}`, `POST /tables/{id}/deactivate` |
| Estaciones de cocina | `GET/POST /kitchen-stations`, `PATCH /kitchen-stations/{id}` |
| Medios de pago / Terminales | `GET/POST /payment-methods`, `GET/POST /pos-terminals` |
| Motivos de cancelación | `GET /cancellation-reasons` (solo lectura — **confirmar que existe, ver GAP 14.C**) |

Endpoints que la UX de este documento necesita y **no están en la
especificación original** — ver detalle en 14.C: `GET /auth/me` (o
equivalente).

---

## 8. RBAC — qué se muestra/oculta/deshabilita por rol

| Área | ADMIN | GERENTE | CAJERO / GARZÓN / COCINA / BODEGA |
|---|---|---|---|
| Empresa | Ver/editar | Oculto | Oculto |
| Locales | Ver/crear/editar/desactivar (toda la empresa) | Ver (solo sus locales), sin escritura | Oculto |
| Usuarios | Ver/crear/editar/desactivar/resetear (toda la empresa) | Ver/crear/editar (solo sus locales, sin ADMIN) | Oculto |
| Roles y permisos | Ver/editar matriz (excepto ADMIN) | Ver (solo lectura) | Oculto |
| Categorías/Productos/Variantes/Modificadores/Mesas/Estaciones/Medios de pago/Terminales | Ver/crear/editar/desactivar | Ver/crear/editar/desactivar | Ver (solo lectura) |
| Motivos de cancelación | Ver | Ver | Ver |

Regla transversal, ya establecida y no renegociable: **el frontend oculta o
deshabilita por UX; el backend es quien decide de verdad.** Si por cualquier
motivo (permiso cambiado mientras había una sesión abierta, race condition,
bug de UI) un usuario dispara una acción sin el permiso real, el backend
responde 403/404 según corresponda y el frontend lo muestra como un error
normal (sección 9), nunca como un caso especial.

---

## 9. Estados y errores

- **Errores de validación (422):** inline, debajo del campo correspondiente,
  usando el mensaje que ya devuelve el backend.
- **401:** el cliente API intenta refrescar el token automáticamente una
  vez (silencioso, sin que el usuario lo note); si el refresh también falla,
  redirige a Login con el mensaje "Tu sesión expiró, ingresa nuevamente" —
  nunca un 401 crudo visible al usuario.
- **403:** toast "No tienes permiso para esta acción" — no debería ocurrir
  casi nunca si el RBAC del frontend está bien implementado, pero se maneja
  igual como caso esperado, no como error técnico.
- **404:** en pantallas de detalle/edición, un `EmptyState` con "Este
  recurso no existe o no tienes acceso" — mensaje idéntico
  independientemente de si el recurso no existe o pertenece a otra
  empresa/local, para no filtrar esa distinción (coincide con la política
  de aislamiento ya definida).
- **Conflictos (409/422 de negocio, ej. SKU duplicado):** inline si el
  backend identifica el campo, toast genérico si no.
- **Errores de red / servidor no disponible:** banner persistente "Sin
  conexión con el servidor" + botón reintentar, sin permitir enviar
  formularios mientras persista (coincide con la decisión ya tomada de
  bloquear operaciones ambiguas sin conexión).
- **Éxito:** toast breve y consistente ("Producto creado", "Cambios
  guardados"), nunca un modal de confirmación adicional para operaciones no
  destructivas.

Nunca se expone un stack trace, código de excepción interno, ni el texto
crudo de una respuesta 500 al usuario — siempre un mensaje traducido a
lenguaje operativo.

---

## 10. Performance

Paginación `limit`/`offset` en todo listado (ya congelado como decisión de
arquitectura, no opcional). Búsquedas con debounce de 300–400ms. Las tabs de
Variantes/Modificadores dentro de la página de Producto cargan sus datos
solo cuando el usuario las abre (lazy), no junto con el tab General.
Cache breve en cliente para respuestas de listado (revalidar al volver a la
pantalla o tras cualquier mutación relacionada — invalidación explícita, no
tiempo arbitrario largo). Assets de íconos tree-shakeables
(`lucide-react` lo permite). Nada de librerías de gráficos pesadas — no hay
datos que graficar todavía.

---

## 11. Accesibilidad

Navegación completa por teclado (tab order lógico, `Escape` cierra
modal/drawer, `Enter` envía formularios). Foco visible siempre (nunca
`outline: none` sin reemplazo). Foco atrapado dentro de modales/drawers
mientras están abiertos. Todo input con `label` asociado (nunca solo
placeholder). Contraste mínimo AA. Objetivos táctiles ≥44×44px en
tablet/teléfono. Anuncios de toast vía región `aria-live`. Tablas con
semántica correcta (`<th scope>` o roles ARIA de grid si se usa un
componente no nativo).

---

## 12. Orden de implementación recomendado

1. Design system + tokens base (Button, Input, Badge, layout base).
2. App shell (Sidebar, Topbar, routing base, breakpoints responsive).
3. Cliente API (fetch wrapper, interceptor de refresh, normalización de
   errores).
4. Autenticación (Login, almacenamiento de token, `AuthContext`).
5. Resolución de permisos (`PermissionGuard`, `LocationContext` — depende de
   que se resuelva el GAP de 14.C antes de este paso).
6. Routing protegido (rutas que exigen sesión y/o permiso).
7. Componentes reutilizables core (`DataTable`, `Modal`, `Drawer`,
   `ConfirmDialog`, `Toast`, `FormField`).
8. Dashboard mínimo.
9. Empresa + Locales.
10. Usuarios + Roles/Permisos.
11. Catálogos simples con el patrón 2.0 (Categorías, Estaciones, Medios de
    pago, Terminales, Motivos de cancelación).
12. Mesas.
13. Productos + Variantes + Modificadores (el bloque más grande, al final
    porque depende de que Categorías y Estaciones ya existan y estén
    probadas, y porque reutiliza todos los componentes ya construidos en
    los pasos anteriores).

---

## 13. Criterios de aceptación

**Genéricos, aplican a toda pantalla del patrón CRUD estándar (2.0):** la
lista carga paginada y refleja el total real; crear valida en frontend y en
backend, y el nuevo registro aparece sin recargar la página manualmente;
editar refleja los cambios inmediatamente; desactivar exige confirmación y
actualiza la lista; las acciones de escritura están ocultas o deshabilitadas
para roles sin el permiso correspondiente; los estados loading/empty/error
se muestran correctamente; el layout responde correctamente en los tres
breakpoints.

**Específicos:**
- **Login:** credenciales inválidas muestra el mensaje genérico; tras 5
  intentos fallidos se muestra el mensaje de bloqueo temporal.
- **Roles:** el rol ADMIN se muestra con todos los permisos marcados y
  deshabilitados; cambiar permisos de otro rol exige confirmación explícita;
  GERENTE ve la matriz pero no puede guardarla.
- **Usuarios:** el multi-select de locales para un GERENTE nunca ofrece un
  local que el propio GERENTE no tiene autorizado.
- **Productos:** el toggle de disponibilidad en la lista es optimista (se
  ve el cambio antes de la respuesta del backend) y revierte visualmente si
  la petición falla; los tabs de Variantes y Modificadores cargan sus datos
  solo al abrirse.

---

## 14. Gaps y decisiones pendientes

### A. LISTO PARA FRONTEND — ENTREGADO (cierre del Módulo 01, los 5 bloques)
Empresa, Locales, Usuarios, Roles (lectura + edición de permisos por ADMIN),
Categorías, Estaciones de cocina, Medios de pago, Terminales POS, Mesas,
Productos + Variantes + Modificadores — las 13 pantallas construidas y
validadas (156 tests backend / 169 tests frontend, sin regresiones). Falta
únicamente el click-through manual final del Product Owner sobre las
pantallas de los Bloques 3-5 (Locales/Empresa/Usuarios/Roles ya se
validaron manualmente en el Bloque 1).

### B. MEJORA UX SIN CAMBIO DE BACKEND (diferidas a propósito, no ahora)
- Editor visual de plano de mesas (drag-and-drop de posición X/Y) — se
  construye junto al módulo POS, cuando el estado de mesa sea información
  viva.
- Reordenamiento drag-and-drop de categorías (hoy: campo numérico editable).
- Modo oscuro.
- Atajos de teclado avanzados para operación rápida (más relevante cuando
  exista POS).
- **Nuevo (cierre Bloque 5):** los modificadores hoy se asocian solo a nivel
  de producto, aunque el modelo de datos ya soporta `product_variant_id`
  para asociarlos a una variante específica (ej. un modificador que solo
  aplica a la variante "Grande"). La UI actual filtra siempre a nivel
  producto — es una simplificación intencional del MVP, no un error; se
  activa cuando exista un caso de negocio real que lo necesite.
- **Nuevo (cierre Bloque 5):** las asociaciones producto↔grupo de
  modificadores no traen el nombre del grupo embebido en la respuesta; el
  frontend lo resuelve cruzando con el listado de grupos. Aceptable con los
  volúmenes actuales (pocos grupos por empresa); si esto migra a paginación
  real en el futuro, conviene que el backend embeba el nombre directamente.

### C. GAP DE API (bloquea o degrada la UX descrita, requiere resolución
antes de implementar los pasos 5 y 8 del orden de implementación)
- **`GET /auth/me` (o equivalente) — el más importante.** Ninguna pantalla
  puede resolver correctamente qué mostrar/ocultar/deshabilitar sin que el
  frontend sepa los permisos efectivos del usuario actual, y el JWT
  deliberadamente no los lleva (decisión ya cerrada, correcta). Sin este
  endpoint, la alternativa sería hardcodear en el frontend un mapeo
  rol→permisos duplicando la lógica que ya vive en `role_permissions` —
  mala práctica, riesgo real de desincronización. Propuesta: un endpoint
  liviano, consultado una vez tras login/refresh y cacheado en memoria de
  sesión (nunca persistido más allá de eso), que devuelva usuario, rol,
  `company_id`, `location_ids` y los códigos de permiso resueltos del rol
  actual — **usado solo para decisiones de UI, la autorización real sigue
  viviendo en el backend en cada request, sin excepción.**
- **Nombre de empresa visible para roles no-ADMIN.** `GET /company` está
  documentado como acceso exclusivo de ADMIN ("otros roles: sin acceso a
  esta pantalla"). Si eso es literal a nivel de API (no solo de pantalla),
  GERENTE no podría obtener el nombre de la empresa para mostrarlo en el
  topbar. Propuesta más simple: que el endpoint de arriba (`/auth/me`)
  incluya el nombre de la empresa como dato de despliegue, sin reabrir el
  permiso de `GET /company` en sí.
- **Confirmar si `cancellation_reasons` tiene endpoint expuesto.** No
  apareció mencionado en tu resumen de alcance de los Incrementos 2/3 —
  puede ser una omisión del resumen o puede no estar implementado. Sin el
  endpoint, la pantalla 2.0 (variante de solo lectura) no se puede
  construir.
- **Endpoint de "activar" simétrico a "desactivar" en catálogos que no sean
  Productos.** La especificación original solo definía
  `POST /products/{id}/activate` explícitamente; para Categorías,
  Estaciones, Mesas, etc., el §G original solo listaba `.../deactivate`. Si
  no existe la contraparte, un registro desactivado quedaría sin forma de
  reactivarse desde el frontend — confirmar contra el OpenAPI real.

### D. DECISIÓN DEL PRODUCT OWNER

- **Tailwind CSS: CERRADO — aceptado.**
- **Modo oscuro: CERRADO — fuera del MVP.**
- **Alcance del Dashboard: CERRADO — centro de configuración/onboarding
  como se describe en 2.2, sin métricas de negocio ficticias.**
- Color primario/acento del design system: **sigue abierto** — no hay marca
  visual definida todavía. No bloquea el Incremento 1 de frontend; se usa un
  tono neutro (azul/gris) como token configurable, reemplazable después sin
  tocar el resto del design system.

---

## Resumen para tu revisión

**Decisiones UX importantes que tomé y quiero que confirmes o corrijas:**
página completa (no modal) para Productos, con tabs; modificadores como
catálogo separado y solo asociado desde el producto, no creado ahí;
toggle de disponibilidad inline y optimista en la lista de productos; Mesas
sin editor visual todavía; Dashboard como centro de configuración, no de
métricas de negocio (porque no hay datos de negocio todavía).

**Gaps que requieren tu decisión antes de autorizar a Codex:** el endpoint
`/auth/me` (14.C, el más importante — bloquea una implementación correcta de
RBAC en el frontend), confirmar `cancellation_reasons` y los endpoints de
reactivación faltantes, y las cuatro decisiones de estilo/alcance de 14.D.

No autoricé nada de implementación — queda esperando tu revisión.