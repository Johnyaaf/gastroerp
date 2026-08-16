# GastroERP — Módulo 01: Core / Configuración y Maestros

**Versión:** 0.5 — corregido y verificado contra el seed real (rol único, 24 permisos reales, presets exactos: ADMIN 24, GERENTE 21, operativos 7 c/u; lectura SÍ requiere permiso granular)
**Depende de:** 01_PRODUCT_REQUIREMENTS.md v0.2, 02_ARCHITECTURE.md v0.3,
03_DATABASE.md v0.3 (los cuatro documentos pasaron por auditoría técnica
sistemática de contradicciones — ver sección P de este documento).
**Estado:** CODE-READY: SÍ. Módulo 01 autorizado para desarrollo, sin
salvedades pendientes.

---

## A. Objetivo del módulo

Construir los maestros y la configuración base que todos los módulos
posteriores (POS, cocina, caja, inventario, recetas, compras, reportes)
necesitan para existir. Este módulo no vende, no cobra, no cocina y no mueve
inventario: solo define **qué existe** (empresa, local, usuarios, roles,
categorías, productos, variantes, modificadores, mesas, estaciones, medios de
pago) y **quién puede tocarlo**.

## B. Alcance

- CRUD de: `companies`, `locations`, `users`, `user_locations` (autorización
  usuario↔local; tabla agregada en auditoría Code-Ready, ver 03_DATABASE.md).
- Gestión (no CRUD completo) de `roles`/`permissions`/`role_permissions`:
  **aclarado en auditoría Code-Ready** — los 6 roles del sistema (ADMIN,
  GERENTE, CAJERO, GARZÓN, COCINA, BODEGA) son un catálogo fijo, sembrado
  automáticamente al crear la empresa. El Módulo 01 **no** incluye crear ni
  eliminar roles, solo editar la matriz de permisos de los roles existentes
  (excepto ADMIN, que no es editable). Ver sección N para el detalle del seed.
- CRUD de: `categories`, `products`, `product_variants`, `modifier_groups`,
  `modifiers`, `product_modifiers`.
- CRUD de: `tables`, `kitchen_stations`.
- CRUD de: `payment_methods`, `pos_terminals`.
- CRUD de: `cancellation_reasons` (catálogo base, con valores de sistema
  precargados por seed, editable solo en el código "Otro").
- Autenticación (login, JWT) y autorización (RBAC) sobre todo lo anterior.
- Auditoría de las operaciones sensibles listadas en la sección J.

## C. Fuera de alcance (explícitamente, para evitar sobre-desarrollo)

- Toma de pedidos, carrito, comandas, KDS.
- Cobro, caja, turnos.
- Movimientos de inventario reales (el campo `stock_actual` existe en el
  modelo de `ingredients`, pero **ese CRUD de ingredientes/insumos y su
  stock queda para el Módulo de Inventario**, no para este módulo — aunque
  `ingredients` se use como referencia en `modifiers.ingredient_id`, no se
  construye su pantalla de gestión aquí).
- Recetas funcionales (cálculo de costo, versión de receta).
- Compras y proveedores.
- Reportes.
- Emisión fiscal (fuera de alcance del producto completo por ahora, ver PRD §5.10).

---

## D. Pantallas

### D.1 Login
- **Objetivo:** autenticar usuario y obtener JWT.
- **Campos:** email, contraseña.
- **Botones:** Ingresar.
- **Validaciones:** email formato válido; contraseña no vacía; máximo 5
  intentos fallidos por usuario en 15 minutos (rate limiting básico).
- **Mensajes de error:** "Credenciales inválidas" (genérico, nunca revelar si
  el email existe o no); "Cuenta desactivada, contacte al administrador".
- **Permisos:** público (sin autenticación previa).

### D.2 Gestión de Empresa
- **Objetivo:** ver y editar los datos de la empresa (una sola empresa por
  instalación en el MVP; el modelo soporta más a futuro).
- **Campos:** razón social, RUT, nombre comercial, estado (activo/inactivo).
- **Botones:** Guardar cambios.
- **Validaciones:** RUT con dígito verificador válido (módulo 11); razón
  social obligatoria.
- **Mensajes de error:** "RUT inválido"; "La razón social es obligatoria".
- **Permisos:** ADMIN (lectura y escritura). Otros roles: sin acceso a esta
  pantalla.
- **Auditoría:** toda edición queda registrada (valor anterior/nuevo).

### D.3 Gestión de Locales
- **Objetivo:** listar, crear, editar locales de la empresa.
- **Campos:** nombre, dirección, moneda, zona horaria, estado.
- **Tabla:** listado con nombre, dirección, estado, cantidad de mesas
  configuradas (informativo).
- **Filtros:** por estado (activo/inactivo).
- **Botones:** Nuevo local, Editar, Desactivar (soft delete lógico —
  desactivar, no eliminar, porque un local con historial de ventas no puede
  borrarse físicamente).
- **Validaciones:** nombre obligatorio y único por empresa; no se puede
  desactivar el único local activo de la empresa (bloquearía toda operación).
- **Mensajes de error:** "Debe existir al menos un local activo".
- **Permisos:** ADMIN (crear/editar/desactivar), GERENTE (solo lectura de su(s)
  local(es) asignado(s)).
- **Auditoría:** creación, edición, desactivación.

### D.4 Gestión de Usuarios
- **Objetivo:** crear y administrar usuarios del sistema.
- **Campos:** nombre, email, contraseña (solo en creación / reseteo), estado,
  **rol asignado** (`role_id`, único — corregido tras auditoría post-Bloque 2
  de frontend: un usuario tiene exactamente un rol, no varios; el texto
  anterior de esta sección decía "roles asignados" en plural y prometía
  `user_roles`, que nunca existió como tabla real), locales autorizados
  (`user_locations` — tabla agregada en auditoría Code-Ready; antes de esa
  corrección no existía ninguna tabla que modelara esta relación).
- **Tabla:** listado con nombre, email, rol, estado.
- **Filtros:** por rol, por estado, por local.
- **Botones:** Nuevo usuario, Editar, Desactivar, Resetear contraseña.
- **Validaciones:** email único por empresa; contraseña con mínimo 8
  caracteres al crear/resetear; **un usuario debe tener al menos un local
  autorizado, sin excepción, incluido ADMIN** (cierre P.3/P.5 — se crea en la
  misma transacción que el usuario).
- **Mensajes de error:** "Este email ya está registrado"; "Debe asignar al
  menos un rol"; "Debe asignar al menos un local"; "No puede asignar un local
  que usted mismo no tiene autorizado".
- **Permisos:** ADMIN administra usuarios y accesos de toda su empresa, sin
  restricción de local. GERENTE puede crear/editar usuarios **solo de los
  locales que él mismo tiene autorizados** (`user_locations` del GERENTE),
  **excepto** asignar el rol ADMIN, y **excepto** autorizar a otro usuario un
  local que el propio GERENTE no tenga autorizado (cierre P.3/P.5 — ambas
  reglas se verifican en `application/`, nunca solo ocultando la opción en el
  frontend).
- **Auditoría:** creación, edición de roles/locales, desactivación, reseteo
  de contraseña (sin registrar la contraseña en sí, solo el evento).

### D.5 Gestión de Roles y Permisos
- **Objetivo:** ver los roles del sistema y su matriz de permisos.
- **Campos:** nombre de rol, lista de permisos (checkboxes agrupados por
  módulo).
- **Botones:** Guardar cambios de permisos.
- **Validaciones:** el rol ADMIN no es editable (siempre tiene todos los
  permisos, para evitar que alguien se auto-bloquee el acceso).
- **Mensajes de error:** "El rol ADMIN no puede modificarse".
- **Permisos:** ADMIN únicamente.
- **Auditoría:** todo cambio de permisos por rol.

### D.6 Gestión de Categorías
- **Objetivo:** crear la jerarquía de categorías de productos.
- **Campos:** nombre, categoría padre (opcional), orden de despliegue, estado.
- **Tabla:** árbol jerárquico (no lista plana), con orden editable
  (drag-and-drop o campo numérico).
- **Botones:** Nueva categoría, Editar, Desactivar.
- **Validaciones:** no permitir ciclos (una categoría no puede ser su propio
  ancestro, directa ni indirectamente); no desactivar una categoría con
  productos activos asociados sin advertencia explícita.
- **Mensajes de error:** "Esta categoría tiene productos activos, reubíquelos
  antes de desactivarla" (bloqueante, no solo advertencia — evita productos
  huérfanos).
- **Permisos:** ADMIN, GERENTE.
- **Auditoría:** creación, edición, desactivación.

### D.7 Gestión de Productos
- **Objetivo:** crear y administrar el catálogo de productos.
- **Campos:** nombre, SKU, categoría, precio de venta, estación de cocina
  (`kitchen_station_id`), ¿tiene receta? (flag informativo — la receta en sí
  se carga en el módulo de Recetas), disponibilidad, estado.
- **Tabla:** listado con nombre, categoría, precio, estación, disponibilidad,
  estado.
- **Filtros:** por categoría, por estación, por disponibilidad, por estado.
- **Botones:** Nuevo producto, Editar, Activar/Desactivar,
  Disponible/No disponible (esta última es una acción rápida operativa,
  distinta de desactivar el producto del catálogo — ver regla en K).
- **Validaciones:** nombre y SKU obligatorios; SKU único por empresa; precio
  de venta > 0; categoría obligatoria; estación de cocina obligatoria si el
  producto se prepara en cocina (se puede marcar un producto como "no
  requiere preparación", ej. una bebida embotellada, y en ese caso la
  estación queda opcional).
- **Mensajes de error:** "El SKU ya existe"; "El precio debe ser mayor a 0";
  "Debe seleccionar una categoría".
- **Permisos:** ADMIN, GERENTE (crear/editar). CAJERO/GARZÓN/COCINA/BODEGA:
  solo lectura (necesitan ver el catálogo para operar, no editarlo).
- **Auditoría:** creación, edición de precio (con valor anterior/nuevo
  explícito, por ser un dato sensible para el negocio), desactivación.

### D.8 Gestión de Variantes (dentro de la pantalla de Producto)
- **Objetivo:** definir variantes de un producto (ej. tamaños).
- **Campos:** nombre de variante, precio override (opcional, si es nulo usa
  el precio del producto base), SKU propio, receta propia (opcional, se
  vincula en Módulo de Recetas, aquí solo queda el campo preparado),
  estación override (opcional).
- **Botones:** Agregar variante, Eliminar variante (solo si no tiene ventas
  históricas asociadas — si las tiene, se desactiva en vez de eliminar).
- **Validaciones:** nombre de variante único dentro del mismo producto.
- **Permisos:** mismos que Gestión de Productos.

### D.9 Gestión de Grupos de Modificadores
- **Objetivo:** crear grupos de modificadores reutilizables y asociarlos a
  productos.
- **Campos:** nombre del grupo, tipo de selección (única/múltiple),
  obligatorio (sí/no), mínimo y máximo de selecciones.
- **Sub-pantalla — Modificadores del grupo:** nombre, precio adicional,
  ingrediente asociado (opcional), cantidad de ingrediente (si aplica).
- **Botones:** Nuevo grupo, Nuevo modificador dentro del grupo, Editar,
  Desactivar.
- **Validaciones:** si `tipo_seleccion = unica`, `max_selecciones` debe ser 1;
  `min_selecciones <= max_selecciones`; si `obligatorio = true`,
  `min_selecciones >= 1`.
- **Mensajes de error:** "Un grupo de selección única no puede permitir más
  de 1 máximo".
- **Permisos:** ADMIN, GERENTE.
- **Auditoría:** creación, edición.

### D.10 Gestión de Mesas
- **Objetivo:** configurar el plano de salón.
- **Campos:** número, nombre, zona, capacidad, posición X/Y (editable
  arrastrando en un plano visual), estado.
- **Tabla / vista:** plano visual del salón (drag and drop) + vista de lista
  como alternativa.
- **Botones:** Nueva mesa, Editar, Desactivar.
- **Validaciones:** número de mesa único por local; capacidad > 0.
- **Mensajes de error:** "Ya existe una mesa con ese número en este local".
- **Permisos:** ADMIN, GERENTE.
- **Nota de estado:** el `estado` de la mesa (`libre, ocupada, reservada,
  en_pago`) es operativo y lo controla el módulo POS, no esta pantalla — aquí
  solo se define la existencia de la mesa; el estado inicial al crearla es
  siempre `libre`.

### D.11 Gestión de Estaciones de Cocina
- **Objetivo:** definir las estaciones (cocina, barra, despacho, etc.) de un
  local.
- **Campos:** nombre, local, estado.
- **Botones:** Nueva estación, Editar, Desactivar.
- **Validaciones:** no desactivar una estación con productos activos
  asignados sin reubicarlos primero (misma lógica que categorías, D.6).
- **Permisos:** ADMIN, GERENTE.

### D.12 Gestión de Medios de Pago y Terminales
- **Objetivo:** definir qué medios de pago acepta el local y sus terminales.
- **Campos (medio de pago):** nombre, tipo (efectivo/tarjeta/transferencia/otro).
- **Campos (terminal):** nombre, proveedor, código de comercio, local.
- **Botones:** Nuevo medio de pago, Nueva terminal, Editar, Desactivar.
- **Validaciones:** al menos un medio de pago activo por local (no se puede
  desactivar el último, análogo a la regla de locales en D.3).
- **Permisos:** ADMIN, GERENTE.

---

## E. Flujos de usuario

```
Crear producto
↓
Seleccionar categoría
↓
Definir precio de venta
↓
Seleccionar estación de cocina (o marcar "no requiere preparación")
↓
Definir disponibilidad
↓
(Opcional) Agregar variantes
↓
(Opcional) Asociar grupos de modificadores
↓
Guardar
↓
Producto queda ACTIVO y DISPONIBLE por defecto
```

```
Crear usuario
↓
Datos básicos (nombre, email)
↓
Asignar un rol (uno solo — ver corrección de D.4)
↓
Asignar al menos un local
↓
Definir contraseña temporal
↓
Guardar
↓
Usuario queda ACTIVO y puede iniciar sesión inmediatamente con la
   contraseña definida al momento de su creación.
```

```
Desactivar categoría con productos activos
↓
Sistema bloquea la acción
↓
Muestra listado de productos afectados
↓
Usuario reubica productos o los desactiva primero
↓
Reintenta desactivar categoría
↓
Ahora sí procede
```

---

## F. Reglas de negocio

1. Ninguna entidad de este módulo se elimina físicamente si tiene relación
   con datos operativos (ventas, movimientos, comandas). Se desactiva con
   `activo = false`, nunca se borra fila. **Corregido en auditoría
   Code-Ready:** no existe columna `deleted_at` en ninguna tabla de este
   módulo; era una referencia a una convención que el resto de los documentos
   nunca llegó a implementar.
2. No puede quedar una empresa sin al menos un local activo, ni un local sin
   al menos un medio de pago activo — ambas reglas existen para que el
   sistema nunca quede en un estado en que sea operativamente imposible
   vender.
3. Un usuario con rol GERENTE puede administrar usuarios **solo de los
   locales que él mismo tiene autorizados** (`user_locations`), nunca puede
   otorgar el rol ADMIN a nadie ni a sí mismo, y nunca puede autorizar a otro
   usuario un local que el propio GERENTE no tenga autorizado. ADMIN
   administra usuarios y accesos de toda su empresa sin esta restricción de
   local (cierre P.3/P.5).
4. El precio de venta de un producto es editable en cualquier momento, pero
   una venta ya realizada **nunca** cambia de precio retroactivamente — esto
   ya está resuelto a nivel de diseño porque `order_items.precio_unitario`
   se copia al momento de la venta, no se recalcula desde `products` (ver
   03_DATABASE.md). Se documenta aquí porque es una regla que el usuario de
   negocio (GERENTE) debe entender: "cambiar el precio no afecta ventas
   pasadas".
5. Desactivar un producto no lo elimina del historial de ventas ni de
   recetas ya vinculadas; solo impide que se pueda vender **nuevamente**
   desde el POS (control que pertenece al Módulo POS, pero la regla de datos
   nace aquí).
6. La distinción entre "producto inactivo" (fuera de catálogo, decisión de
   negocio de mediano plazo) y "producto no disponible" (agotado hoy, se
   reactiva mañana) es intencional y se mantiene como dos campos separados
   (`activo` y `disponible`) — confirmar con GERENTE del restaurante real
   que este es el comportamiento esperado antes de construir el Módulo POS,
   porque de esto depende cómo se filtra el menú visible al garzón.
7. **Aislamiento multi-tenant (nueva, auditoría Code-Ready):** todo caso de
   uso de este módulo recibe `company_id` desde el JWT del usuario
   autenticado, nunca desde el body o query del request, y lo aplica como
   filtro obligatorio en cada query. Si el recurso solicitado (por ejemplo,
   `PATCH /products/{id}` con un `id` de otra empresa) no pertenece a la
   empresa del JWT, la respuesta es **404**, nunca 403 — confirmar
   inexistencia en vez de confirmar existencia-en-otro-tenant. Esta regla
   aplica a las 17 entidades del módulo sin excepción y debe estar cubierta
   por tests (ver sección O).
8. **Roles company-scoped (nueva, auditoría Code-Ready):** editar la matriz
   de permisos de un rol (pantalla D.5) solo afecta la copia de ese rol
   perteneciente a la empresa del usuario autenticado — nunca a otras
   empresas. Ver 03_DATABASE.md §2 para el detalle de por qué `roles` necesitó
   `company_id` propio.

---

## G. API (conceptual — no se implementa todavía)

```
POST   /api/v1/auth/login
POST   /api/v1/auth/refresh

GET    /api/v1/company
PATCH  /api/v1/company

GET    /api/v1/locations
POST   /api/v1/locations
GET    /api/v1/locations/{id}
PATCH  /api/v1/locations/{id}
POST   /api/v1/locations/{id}/deactivate

GET    /api/v1/users
POST   /api/v1/users
GET    /api/v1/users/{id}
PATCH  /api/v1/users/{id}
POST   /api/v1/users/{id}/deactivate
POST   /api/v1/users/{id}/reset-password
PUT    /api/v1/users/{id}/locations   # reemplaza el set completo de locales autorizados

GET    /api/v1/roles
GET    /api/v1/roles/{id}/permissions
PATCH  /api/v1/roles/{id}/permissions

GET    /api/v1/categories
POST   /api/v1/categories
PATCH  /api/v1/categories/{id}
POST   /api/v1/categories/{id}/deactivate

GET    /api/v1/products
POST   /api/v1/products
GET    /api/v1/products/{id}
PATCH  /api/v1/products/{id}
POST   /api/v1/products/{id}/activate
POST   /api/v1/products/{id}/deactivate
POST   /api/v1/products/{id}/toggle-availability

POST   /api/v1/products/{id}/variants
PATCH  /api/v1/products/{id}/variants/{variant_id}
DELETE /api/v1/products/{id}/variants/{variant_id}   # solo si sin historial

GET    /api/v1/modifier-groups
POST   /api/v1/modifier-groups
PATCH  /api/v1/modifier-groups/{id}
POST   /api/v1/modifier-groups/{id}/modifiers
PATCH  /api/v1/modifier-groups/{id}/modifiers/{modifier_id}

GET    /api/v1/tables
POST   /api/v1/tables
PATCH  /api/v1/tables/{id}
POST   /api/v1/tables/{id}/deactivate

GET    /api/v1/kitchen-stations
POST   /api/v1/kitchen-stations
PATCH  /api/v1/kitchen-stations/{id}

GET    /api/v1/payment-methods
POST   /api/v1/payment-methods
GET    /api/v1/pos-terminals
POST   /api/v1/pos-terminals
```

---

## H. Base de datos

Tablas involucradas en este módulo (ya definidas y corregidas en
`03_DATABASE.md`, secciones 2, 3, 4 parcial y 6 parcial — **corregido: no
existe `user_roles`, `users.role_id` es FK directa a un solo rol**):
`companies, locations, users, user_locations, roles, permissions,
role_permissions, categories, products, product_variants,
modifier_groups, modifiers, product_modifiers, tables, kitchen_stations,
payment_methods, pos_terminals, cancellation_reasons` — 19 tablas en total.

Restricciones clave que este módulo debe implementar a nivel de base de datos
(no solo de aplicación):
- `products.sku` UNIQUE por `company_id`.
- `users.email` UNIQUE por `company_id`.
- `tables.numero` UNIQUE por `location_id`.
- `categories`: constraint de no-ciclo (se valida en `application/`, no es
  expresable como CHECK simple en PostgreSQL; se cubre con test específico).
- Todas las FK a `company_id` / `location_id` indexadas.

Índices recomendados: `products(company_id, category_id, activo)`,
`users(company_id, email)`, `tables(location_id, numero)`.

---

## I. Permisos (matriz resumen)

| Acción | ADMIN | GERENTE | CAJERO/GARZÓN/COCINA/BODEGA |
|---|---|---|---|
| Editar empresa | Sí | No | No |
| Crear/editar/desactivar local | Sí | No (solo lectura) | No |
| Crear/editar usuario | Sí, toda la empresa | Sí, solo en sus locales autorizados, sin otorgar ADMIN ni locales que él mismo no tenga | No |
| Editar matriz de permisos de roles | Sí | No | No |
| CRUD categorías/productos/variantes/modificadores | Sí | Sí | Solo lectura |
| CRUD mesas/estaciones/medios de pago/terminales | Sí | Sí | Solo lectura |

---

## J. Auditoría

Generan registro en `audit_logs` (usuario, fecha, acción, entidad, entidad_id,
valor anterior, valor nuevo):
- Toda edición de empresa.
- Creación, edición y desactivación de locales.
- Creación, edición de roles/locales asignados, desactivación y reseteo de
  contraseña de usuarios.
- Todo cambio de matriz de permisos por rol.
- Edición de precio de productos (con antes/después explícito).
- Desactivación de productos, categorías, estaciones, mesas, medios de pago.

No requieren auditoría (para no generar ruido innecesario): lecturas simples,
alternar disponibilidad de un producto (es operativo y de alta frecuencia,
no una decisión estructural — se podría reconsiderar si en el restaurante
real se detecta abuso de esta función).

---

## K. Validaciones (casos normales y límite)

- Crear producto sin categoría → rechazado.
- Crear producto con SKU duplicado en la misma empresa → rechazado.
- Crear variante con nombre duplicado en el mismo producto → rechazado.
- Desactivar la única mesa de un local, o no tener mesas registradas → permitido.
  **Decisión definitiva confirmada:** un local puede tener cero mesas y seguir
  siendo válido (locales de mostrador, delivery o retiro sin infraestructura
  de salón). No existe regla de "mínimo una mesa", a diferencia de local
  activo o medio de pago activo.
- Desactivar categoría con subcategorías activas → **decisión definitiva
  confirmada: se BLOQUEA**, misma filosofía de integridad que categorías con
  productos activos. No hay desactivación en cascada. El sistema rechaza la
  operación y el usuario debe desactivar o reubicar primero las subcategorías
  afectadas.
- Crear grupo de modificadores de selección única con `max_selecciones > 1`
  → rechazado.
- Usuario GERENTE intenta asignar rol ADMIN a otro usuario → rechazado con
  mensaje explícito, no solo ocultar la opción en el frontend (la validación
  vive en `application/`, el frontend solo la refleja).

---

## L. Criterios de aceptación

```
DADO un usuario ADMIN
CUANDO crea un producto con nombre, SKU único, categoría y precio válidos
ENTONCES el producto queda registrado como ACTIVO y DISPONIBLE.

DADO un usuario ADMIN
CUANDO intenta crear un producto con un SKU ya existente en la misma empresa
ENTONCES el sistema rechaza la operación con el mensaje "El SKU ya existe".

DADO un usuario GERENTE
CUANDO intenta asignar el rol ADMIN a otro usuario
ENTONCES el sistema rechaza la operación, incluso si la envía directamente
  contra la API sin pasar por el frontend.

DADO un local que es el único activo de la empresa
CUANDO un ADMIN intenta desactivarlo
ENTONCES el sistema rechaza la operación con el mensaje
  "Debe existir al menos un local activo".

DADO una categoría con productos activos asociados
CUANDO un GERENTE intenta desactivarla
ENTONCES el sistema rechaza la operación y muestra el listado de productos
  afectados.

DADO una categoría con subcategorías activas
CUANDO un GERENTE intenta desactivarla
ENTONCES el sistema rechaza la operación (sin desactivación en cascada) y
  muestra el listado de subcategorías afectadas.

DADO un local sin mesas registradas
CUANDO se consulta si el local es válido para operar
ENTONCES el sistema lo considera válido (local de mostrador/delivery/retiro).

DADO un grupo de modificadores con tipo_seleccion = "unica"
CUANDO se intenta guardar con max_selecciones = 2
ENTONCES el sistema rechaza la operación.

DADO cualquier edición de precio de un producto
CUANDO se guarda el cambio
ENTONCES queda un registro en audit_logs con el valor anterior y el nuevo.

DADO un usuario nuevo sin ningún local asignado
CUANDO se intenta guardar
ENTONCES el sistema rechaza la operación con el mensaje "Debe asignar al
  menos un local" (cierre P.3/P.5).

DADO un GERENTE autorizado solo en el Local A
CUANDO intenta autorizar a otro usuario en el Local B (donde el GERENTE no
  tiene acceso)
ENTONCES el sistema rechaza la operación, incluso si la envía directamente
  contra la API (cierre P.3/P.5).

DADO un usuario del Local A que consulta/edita un recurso con location_id
  del Local B, en la misma empresa
CUANDO no tiene una fila en user_locations para el Local B y no es ADMIN
ENTONCES el sistema responde 404 (cierre P.3/P.5).
```

---

## M. Decisiones — CERRADAS

Confirmadas y autorizadas por el Product Owner. Ya incorporadas al resto del
documento (flujo E, sección F, sección K, criterios de aceptación en L).

1. **Cambio de contraseña obligatorio en primer login:** FUERA DEL MVP. El
   usuario inicia sesión inmediatamente con la contraseña definida al
   crearse. El reseteo de contraseña por un ADMIN sigue disponible
   (endpoint `POST /users/{id}/reset-password`, ya definido en sección G).
   Queda anotado como `FUTURE_FEATURE`: forzar cambio de contraseña en primer
   login o tras un reseteo administrativo.
2. **Mínimo de mesas por local:** SIN MÍNIMO. Un local con cero mesas es
   válido (mostrador, delivery, retiro). Esta es la única entidad de
   configuración del Módulo 01 sin regla de "al menos uno activo" — se
   distingue explícitamente de local activo y medio de pago activo, que sí
   la tienen.
3. **Desactivación de categorías con subcategorías activas:** BLOQUEAR, sin
   cascada. Misma filosofía que categorías con productos activos.

**Fase 0: cerrada. Módulo 01: autorizado para desarrollo**, con el alcance
estrictamente definido en la sección B de este documento — no se agregan
funcionalidades fuera de lo aquí especificado.

---

## N. Datos semilla y estrategia de migraciones (nueva, auditoría Code-Ready)

Esto no estaba definido y es exactamente el tipo de decisión que Codex no
debe inventar por su cuenta.

### N.1 Catálogo de permisos del Módulo 01

**Corregido tras auditoría post-Bloque 2 de frontend — 24 códigos reales,
no 22.** Extraído en vivo de `domain/permissions/catalog.py` por Codex,
verificado contra `frontend/src/lib/permissions.ts` (coinciden). Este es el
listado real y cerrado — no se agregan permisos nuevos sin actualizar este
documento:

| Grupo | Código | Descripción |
|---|---|---|
| Usuarios | `users.view` | Ver usuarios de la empresa |
| | `users.create` | Crear usuarios |
| | `users.edit` | Editar usuarios (rol y locales asignados) |
| | `users.deactivate` | Desactivar usuarios |
| | `users.reset_password` | Resetear contraseña de usuarios |
| Roles y permisos | `roles.view` | Ver roles y su matriz de permisos |
| | `roles.manage_permissions` | Editar la matriz de permisos por rol |
| Empresa | `company.manage` | Ver y editar los datos de la empresa |
| Locales | `locations.view` | Ver locales de la empresa |
| | `locations.manage` | Crear, editar y desactivar locales |
| Categorías | `categories.view` | Ver categorías de productos |
| | `categories.manage` | Crear, editar y desactivar categorías |
| Mesas | `tables.view` | Ver mesas de un local |
| | `tables.manage` | Crear, editar y desactivar mesas |
| Estaciones de cocina | `kitchen_stations.view` | Ver estaciones de cocina |
| | `kitchen_stations.manage` | Crear y editar estaciones de cocina |
| Medios de pago y terminales | `payment_methods.view` | Ver medios de pago |
| | `payment_methods.manage` | Crear, editar y desactivar medios de pago |
| | `pos_terminals.view` | Ver terminales de cobro |
| | `pos_terminals.manage` | Crear, editar y desactivar terminales |
| Productos | `products.view` | Ver productos, variantes y modificadores |
| | `products.manage` | Crear/editar/activar/desactivar productos, variantes y modificadores asociados |
| Grupos de modificadores | `modifier_groups.view` | Ver grupos de modificadores |
| | `modifier_groups.manage` | Crear, editar y desactivar grupos y sus modificadores |

**Confirmado tras auditoría post-Bloque 2 — la "Regla de lectura" original
de este documento era incorrecta, no vestigial.** Codex verificó en estático
(grep de los 63 usos de `require_permission`) y en runtime (test real que
prueba un CAJERO recibiendo 403 en `GET /users` por falta de `users.view`)
que los 10 códigos `.view` del catálogo se verifican de verdad en cada
endpoint `GET` correspondiente. La lectura **sí requiere permiso granular**
en este sistema — se elimina la "Regla de lectura" anterior, era una
suposición de diseño que nunca se implementó así.

### N.2 Datos de sistema vs. datos del restaurante

**Datos de sistema (semilla obligatoria, migración de Alembic, iguales para
todas las empresas):**
- `permissions`: los 24 códigos reales de N.1, insertados en la primera
  migración del Módulo 01.
- `cancellation_reasons`: los 4 códigos fijos ya definidos en 03_DATABASE.md
  §7 (`producto_preparado_insumos_usados`, `insumos_recuperables`,
  `error_preparacion`, `otro`).

**Datos de sistema sembrados por lógica de aplicación (no por migración
estática), en el momento de crear una empresa nueva — decisión definitiva
tras cierre P.3/P.5:**

Las 6 filas de `roles` para esa `company_id`, cada una con un preset inicial
de permisos **no vacío**, coherente con su responsabilidad. El seed se
implementa como una función pura (`seed_default_roles(company_id)` en
`application/companies/`), a partir de una constante versionada en código
(no SQL disperso), para que sea reproducible y auditable como pediste.

**Tabla de presets — CONFIRMADA contra el seed real (query directa a
`role_permissions` en `gastroerp_test`, no solo lectura de código). Los
números de la versión anterior de este documento (17/22/0) eran
incorrectos: ADMIN nunca se contrastó tras la corrección a 24 códigos, y
"17"/"0" eran estimaciones conceptuales que nunca se verificaron contra el
preset real de `catalog.py`.**

| Rol | Cantidad real | Permisos otorgados en el seed |
|---|---|---|
| ADMIN | 24 | Todos los permisos, y automáticamente cualquier permiso nuevo que agreguen módulos futuros (regla de sincronización, 02_ARCHITECTURE §3). |
| GERENTE | 21 | Todos excepto `company.manage`, `locations.manage`, `roles.manage_permissions` (los 3 ADMIN-only ya cerrados en D.2/D.3/D.5): `users.view/create/edit/deactivate/reset_password`, `roles.view`, `locations.view`, y los `.view`/`.manage` completos de categorías, mesas, estaciones, medios de pago, terminales, productos y grupos de modificadores. |
| CAJERO, GARZÓN, COCINA, BODEGA | 7 (idéntico entre los cuatro) | `categories.view, tables.view, kitchen_stations.view, payment_methods.view, pos_terminals.view, products.view, modifier_groups.view` — solo lectura operativa, sin `users.view`, `roles.view` ni `locations.view`. |

**Corregido — por qué CAJERO/GARZÓN/COCINA/BODEGA NO están en 0 (el texto
anterior de esta sección afirmaba que sí, era incorrecto):** como la lectura
sí requiere permiso granular (corrección de N.1), estos cuatro roles
necesitan sus 7 `.view` operativos solo para poder **consultar** el menú,
las mesas y los catálogos del Módulo 01 — sin eso, ni siquiera podrían ver
la carta o las mesas configuradas, que es información que van a necesitar
apenas exista un POS. Lo que sigue diferido, y ahí sí se mantiene la lógica
original, es el **preset operativo específico** (abrir caja, cobrar, tomar
pedidos, cambiar estados de comanda, ajustar inventario) — esos permisos
todavía no existen en el catálogo porque los módulos que los implementan
(POS, Caja, Cocina/KDS, Inventario) no están especificados. La regla de
sincronización sigue igual: cada módulo futuro agrega sus permisos nuevos al
catálogo global y, en el mismo paso, se los otorga al rol correspondiente
para cada empresa existente.

**Preset diferido de CAJERO** (se activa al especificar el Módulo de Caja/POS):
operaciones de caja, consulta de pedidos, cobros, medios de pago según
función; sin permisos sobre maestros estructurales.

**Preset diferido de GARZÓN** (se activa al especificar el Módulo POS):
consulta de menú, consulta de mesas de sus locales autorizados, creación y
modificación de pedidos según reglas del POS, envío de comandas, consulta de
estado de sus pedidos; sin permisos sobre productos, precios, usuarios ni
configuración.

**Preset diferido de COCINA** (se activa al especificar el Módulo de
Cocina/KDS): consulta de comandas/KDS, cambio de estados de preparación que
correspondan a cocina, consulta de productos necesarios para preparar; sin
acceso a configuración administrativa, caja ni gestión de usuarios.

**Preset diferido de BODEGA** (se activa al especificar el Módulo de
Inventario): gestión de inventario, recepciones, ajustes y movimientos
autorizados para este rol; sin acceso a caja, usuarios ni configuración
administrativa.

**Datos del restaurante (creados por el usuario, no sembrados):**
`companies`, `locations`, `users`, `categories`, `products`,
`product_variants`, `modifier_groups`, `modifiers`, `tables`,
`kitchen_stations`, `payment_methods`, `pos_terminals`.

**Seed de desarrollo (solo para este entorno local, no para producción):**
una migración/fixture separada, claramente marcada como `dev-only`, que crea
una empresa de prueba + su primer usuario ADMIN (con su fila correspondiente
en `user_locations` apuntando al primer local de esa empresa), para poder
probar el login end-to-end sin pasar por un flujo de "alta de empresa" que el
Módulo 01 no incluye (crear la primera empresa+admin del sistema es,
deliberadamente, fuera de alcance de un CRUD — se resuelve por seed/script,
no por pantalla).

### N.3 Orden de migraciones

Una sola migración para el Módulo 01, con las tablas en este orden de
dependencia (cada una depende de que la anterior ya exista):
`companies → locations → users → user_locations → roles → permissions →
role_permissions → categories → kitchen_stations →
payment_methods → pos_terminals → products → product_variants →
modifier_groups → modifiers → product_modifiers → tables →
cancellation_reasons`, seguida del seed de `permissions` y
`cancellation_reasons` (N.2). No se generan migraciones separadas por
pantalla ni por sprint — una migración cohesiva por módulo, tal como ya
estableciste para el scaffold de Fase 1.

---

## O. Estrategia de tests obligatoria (nueva, auditoría Code-Ready)

Ningún endpoint de este módulo se considera terminado (ver Definition of Done,
01_PRODUCT_REQUIREMENTS §8) sin, como mínimo, esta cobertura:

**Tests de dominio** (sin BD): validación de RUT con dígito verificador;
cálculo de si una categoría formaría un ciclo; validación de
`min_selecciones <= max_selecciones` en grupos de modificadores.

**Tests de casos de uso** (`application/`, con infraestructura mockeada): por
cada entidad, al menos un caso feliz y un caso de regla de negocio violada
(ej. "crear producto sin categoría lanza error de validación", no un test
que solo verifique que el endpoint responde 200).

**Tests de API** (con base de datos de test real): un test por endpoint de
escritura que confirme el contrato HTTP completo (status code, forma del
JSON de respuesta, error 4xx en el caso negativo correspondiente).

**Tests de permisos (obligatorio, no opcional):** por cada acción restringida
por rol en la matriz de la sección I, al menos un test que confirme que un
rol sin el permiso recibe 403, y uno que confirme que el rol correcto puede
ejecutar la acción. Caso específico obligatorio: GERENTE intentando otorgar
rol ADMIN debe fallar incluso golpeando la API directamente (ya está como
criterio de aceptación en L, pero debe existir como test automatizado, no
solo como criterio documentado).

**Tests de constraints de base de datos:** SKU duplicado en la misma empresa
rechazado a nivel de base de datos (no solo de aplicación — confirmar que el
UNIQUE constraint existe); email duplicado igual; número de mesa duplicado
por local igual.

**Tests de aislamiento multi-tenant (obligatorio, nuevo en esta auditoría):**
crear dos empresas de prueba en el mismo test; confirmar que el usuario de la
empresa A recibe 404 al pedir un recurso (`GET /products/{id}`,
`GET /users/{id}`, etc.) que pertenece a la empresa B; confirmar que editar la
matriz de permisos de un rol en la empresa A no altera la matriz del rol del
mismo nombre en la empresa B. Esta suite se agrega **antes** de dar por
cerrado el Módulo 01, no se pospone — es la validación directa de la
corrección de RBAC de esta auditoría.

**Tests de autorización por local (obligatorio, cierre P.3/P.5):** un GERENTE
autorizado solo en el Local A no puede leer ni escribir recursos del Local B
de su propia empresa (404); un GERENTE no puede autorizar a otro usuario en
un local que él mismo no tiene autorizado; un ADMIN sí puede operar sobre
cualquier local de su empresa sin fila en `user_locations`; crear un usuario
sin ningún local falla; desactivar el último local autorizado de un usuario
falla.

**Tests de seed reproducible (obligatorio, cierre P.3/P.5):** crear una
empresa nueva y confirmar que quedan sembrados los 6 roles con exactamente
los permisos definidos en la tabla de N.2 (21 para GERENTE, 24 para ADMIN, 7
para cada uno de los otros cuatro) — un test de snapshot/lista exacta, no
solo "tiene más de cero permisos".

**Tests de casos negativos ya cubiertos como criterios de aceptación** en la
sección L deben implementarse literalmente, uno por uno, no resumirse.

---

## P. Entrega de la auditoría Code-Ready

### P.1 Lista de problemas encontrados

1. Nombre de tipo de movimiento de inventario inconsistente entre documentos
   (`CONSUMO_RECETA` vs `VENTA_CONSUMO_RECETA`).
2. Convención de soft delete prometida (`eliminado_en/eliminado_por` o
   `deleted_at/deleted_by`) que ninguna tabla real implementaba.
3. Nombre de columna de tenant inconsistente (`tenant_id` en el texto de
   02/03 vs `company_id`, el único que existe realmente en las tablas).
4. Frase desactualizada sobre ruteo de cocina "por categoría/receta" cuando
   la decisión final fue ruteo por producto.
5. **Entidad faltante:** no existía tabla para "locales autorizados" por
   usuario, aunque la pantalla D.4 la exigía como campo obligatorio.
6. **Problema de aislamiento multi-tenant en RBAC:** `roles` era global sin
   `company_id`, lo que habría permitido que el ADMIN de una empresa
   modificara los roles de todas las demás empresas del sistema.
7. Ausencia de definición de expiración/rotación de refresh token y de qué
   ocurre con un JWT vigente si el usuario se desactiva.
8. Ausencia de un catálogo concreto de códigos de permiso — la tabla
   `permissions` se mencionaba constantemente sin nunca enumerarse.
9. Ambigüedad sobre si los roles son creables por el usuario o un catálogo
   fijo sembrado (nunca se dijo explícitamente).
10. Tipos de movimiento de inventario `DEVOLUCION_COMPRA`, `DEVOLUCION_VENTA`
    y `TRANSFERENCIA` sin columna de origen definida (`TRANSFERENCIA` sigue
    sin resolver, documentado como deuda para el Módulo de Inventario).
11. Falta de regla explícita de aislamiento por tenant a nivel de aplicación
    (qué hacer cuando un request pide un recurso de otra empresa).

### P.2 Lista de correcciones realizadas

Todas aplicadas directamente en 01/02/03/04, no solo señaladas: unificación
de nombres (1, 3, 4), corrección de la sección de soft delete en
02_ARCHITECTURE (2), tabla nueva `user_locations` (5), `roles.company_id` +
reescritura de la sección de seguridad de 02_ARCHITECTURE con la regla de
aislamiento explícita (6, 11), sección 3.1 nueva sobre sesión/expiración/
revocación (7), sección N nueva con el catálogo de permisos y la política
de seed (8, 9), regla de integridad §10.6 documentando la deuda de
`TRANSFERENCIA` (10).

### P.3 Decisiones de negocio — CERRADO

Ambas decisiones pendientes fueron resueltas por el Product Owner y ya están
incorporadas al documento:

1. **Reglas de `user_locations`:** mínimo un local por usuario (incluido
   ADMIN), acceso limitado a locales autorizados salvo ADMIN, GERENTE no
   puede administrar ni autorizar fuera de sus propios locales, aislamiento
   por empresa innegociable incluso manipulando la API directamente,
   verificación en `application/` — ver D.4, F.2-F.3, N, L y O actualizados.
2. **Preset de permisos por rol:** ADMIN con todos los permisos actuales +
   sincronización automática con permisos futuros; GERENTE con un subconjunto
   (todo excepto lo ADMIN-only ya cerrado en D.2/D.3/D.5); CAJERO, GARZÓN,
   COCINA y BODEGA con 0 permisos de Módulo 01 hoy (no tienen escritura sobre
   configuración) pero con su preset operativo completo **documentado y
   diferido** a cuando se especifiquen los módulos de Caja/POS/KDS/Inventario
   — ver N.2 para el detalle exacto y la justificación de por qué no se
   siembra hoy.

### P.4 Riesgos técnicos / deuda técnica

- RLS de PostgreSQL sigue sin implementarse (mitigado por la regla de
  aislamiento explícita en `application/`, pero es una capa, no dos).
- Refresh token stateless: revocar a todos los usuarios a la vez solo es
  posible rotando `JWT_SECRET_KEY` (desloguea a todo el mundo). Aceptado
  para el tamaño de equipo actual.
- Ventana de hasta 60 minutos en que un usuario recién desactivado conserva
  acceso con su access token vigente.
- `TRANSFERENCIA` en `inventory_movements` sin modelo de datos — bloqueará
  el diseño del Módulo de Inventario si no se resuelve antes de esa fase.
- La regla de "categorías sin ciclos" no es expresable como constraint de
  PostgreSQL; depende enteramente de tests (ya exigidos en la sección O).
- **Nuevo (cierre P.3/P.5):** la regla de sincronización automática de
  permisos nuevos hacia ADMIN (02_ARCHITECTURE §3) y la activación de los
  presets diferidos de CAJERO/GARZÓN/COCINA/BODEGA (N.2) dependen de que cada
  módulo futuro implemente correctamente ese paso de migración — si se
  olvida, ADMIN quedaría sin un permiso nuevo o un rol operativo quedaría sin
  su preset. Se documenta aquí para que quede como checklist obligatorio al
  especificar cada módulo siguiente, no como algo que "ya quedó resuelto para
  siempre".

### P.5 Confirmación

**CODE-READY: SÍ, sin salvedades pendientes.** Las dos correcciones
estructurales (roles/user_locations) y la política de presets de permisos
fueron aceptadas y aplicadas. No queda ninguna decisión de negocio abierta
para el Módulo 01.

---

## AUTORIZACIÓN PREPARADA PARA CODEX

Cuando confirmes P.3 y P.5, esto es lo que Codex debe implementar en el
Módulo 01, en este orden, siguiendo el mismo patrón ya usado en `companies`/
`locations` (modelo → migración → caso de uso → endpoint → test, un
incremento validado a la vez, sin avanzar al siguiente sin confirmación):

1. `users` + `user_locations` + autenticación (login, JWT access/refresh
   según 02_ARCHITECTURE §3.1) + endpoint de salud ya existente sin tocar.
2. `roles` (company-scoped) + `permissions` (seed de los 24 códigos reales
   de N.1) + `role_permissions` (sin `user_roles` — `users.role_id` es FK
   única) + lógica de seed de roles al crear empresa con los presets de N.2
   una vez verificados contra el seed real (ADMIN todos, GERENTE subset, los otros
   cuatro 7 cada uno) + RBAC obligatorio en `application/` (permission
   checks + aislamiento por `company_id` y por `user_locations`, 404 en
   cross-tenant y cross-local).
3. `categories` (con validación de no-ciclo) + `kitchen_stations` +
   `payment_methods` + `pos_terminals`.
4. `products` + `product_variants` + `modifier_groups` + `modifiers` +
   `product_modifiers`.
5. `tables` + `cancellation_reasons` (seed).
6. Suite de tests de aislamiento multi-tenant (sección O) como cierre del
   módulo, antes de considerarlo terminado.

No se implementa nada de esto todavía — queda preparado para tu autorización
explícita, tal como pediste.
