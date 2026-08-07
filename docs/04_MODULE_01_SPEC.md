# GastroERP — Módulo 01: Core / Configuración y Maestros

**Versión:** 0.1
**Depende de:** 01_PRODUCT_REQUIREMENTS.md, 02_ARCHITECTURE.md, 03_DATABASE.md
(los tres ya corregidos tras revisión de Fase 0)
**Estado:** Propuesto para validación — no autorizado para desarrollo todavía.

---

## A. Objetivo del módulo

Construir los maestros y la configuración base que todos los módulos
posteriores (POS, cocina, caja, inventario, recetas, compras, reportes)
necesitan para existir. Este módulo no vende, no cobra, no cocina y no mueve
inventario: solo define **qué existe** (empresa, local, usuarios, roles,
categorías, productos, variantes, modificadores, mesas, estaciones, medios de
pago) y **quién puede tocarlo**.

## B. Alcance

- CRUD de: `companies`, `locations`, `users`, `roles`, `permissions`,
  `role_permissions`, `user_roles`.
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
  roles asignados, locales autorizados.
- **Tabla:** listado con nombre, email, roles, estado.
- **Filtros:** por rol, por estado, por local.
- **Botones:** Nuevo usuario, Editar, Desactivar, Resetear contraseña.
- **Validaciones:** email único por empresa; contraseña con mínimo 8
  caracteres al crear/resetear; un usuario debe tener al menos un rol y al
  menos un local autorizado.
- **Mensajes de error:** "Este email ya está registrado"; "Debe asignar al
  menos un rol"; "Debe asignar al menos un local".
- **Permisos:** ADMIN. GERENTE puede crear/editar usuarios de su local
  **excepto** asignar el rol ADMIN (un GERENTE no puede crearse a sí mismo ni
  a otro un acceso mayor al suyo).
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
Asignar al menos un rol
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
   con datos operativos (ventas, movimientos, comandas). Se desactiva
   (`activo = false` o `deleted_at`), nunca se borra fila.
2. No puede quedar una empresa sin al menos un local activo, ni un local sin
   al menos un medio de pago activo — ambas reglas existen para que el
   sistema nunca quede en un estado en que sea operativamente imposible
   vender.
3. Un usuario con rol GERENTE puede administrar usuarios de su(s) local(es)
   pero nunca puede otorgar el rol ADMIN a nadie, ni a sí mismo.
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
`03_DATABASE.md`, secciones 2, 3, 4 parcial y 6 parcial):
`companies, locations, users, roles, permissions, role_permissions,
user_roles, categories, products, product_variants, modifier_groups,
modifiers, product_modifiers, tables, kitchen_stations, payment_methods,
pos_terminals, cancellation_reasons`.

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
| Crear/editar usuario | Sí | Sí (sin otorgar ADMIN) | No |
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
