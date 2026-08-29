# GastroERP — Módulo 04: Frontend de Recetas / Inventario (Especificación)

**Versión:** 1.0 — CODE-READY
**Depende de:** `10_MODULE_04_SPEC.md` v1.6 (backend, cerrado, 4
incrementos, verificado end-to-end con datos reales), `05_FRONTEND_MODULE_01_SPEC.md`
v0.3 (reutilización de infraestructura administrativa).
**Estado:** CODE-READY. Sin gaps de API, sin decisiones de negocio
pendientes — los 3 endpoints críticos ya se probaron de punta a punta
contra el backend real antes de escribir este documento.

---

## A. Objetivo

Activar el tab **"Receta"** de `ProductoFormPage` (Módulo 01),
deshabilitado desde su construcción, y dar una interfaz real a
Ingredientes, Recetas, stock por local y trazabilidad de movimientos —
todo lo que hoy solo existe por API.

## B. Alcance

Pantallas de Ingredientes y Unidades de medida (patrón CRUD estándar del
Módulo 01), pantalla de Recetas con su versionado, activación del tab
Receta en Productos (incluido el override de receta por variante,
verificado end-to-end), vista de stock por local, vista de movimientos/
trazabilidad, y el flujo de cancelación con elección de merma/devolución
dentro del panel de orden del Módulo 02 (extensión puntual).

## C. Fuera de alcance

Conteo físico, ajustes manuales de stock (categoría B del backend — no
existen esos endpoints, no se construye UI para ellos). Costeo real (CPP
alimentado por compras) — sigue en 0 hasta que exista el módulo de
Compras. Reportes de varianza teórico vs. real (dependen de categoría B).

---

## D. Reutilización del Módulo 01/02 (confirmado, sin rediseño)

Se reutiliza sin cambios: `DataTable`+`Drawer`+`ConfirmDialog`+`Toast`
(patrón CRUD estándar), `PermissionGuard`, cliente API con paginación ya
establecida, `CatalogContext` del modo POS (para resolver nombres de
producto en la vista de movimientos), y el propio `ProductoFormPage`/
`ProductoVariantesTab` del Módulo 01 — se **extienden**, no se duplican.

**Nuevo, necesario:** `StatusBadge` para `recipes` (vigente/histórica),
selector de receta en el drawer de variante, `CancellationModal` del
Módulo 02 extendido con el paso de merma/devolución.

---

## E. Pantallas

### E.1 Unidades de medida e Ingredientes
Patrón CRUD estándar del Módulo 01, sin variaciones. `Ingredients` es
company-scoped (confirmado) — sin selector de local en el formulario de
creación.

### E.2 Recetas (pantalla nueva, o tab dentro de Productos — ver decisión
en §I)
Lista de recetas por producto, con indicador de versión vigente. Crear
una receta nueva para un producto sin receta = versión 1. **Editar una
receta vigente = cerrar la versión actual y crear una nueva** (confirmado
en backend, `PATCH /recipes/{id}`) — el frontend debe comunicar esto
explícitamente ("Esto creará una nueva versión de la receta; la versión
anterior queda archivada, no se pierde") antes de confirmar, no como una
edición silenciosa.

Formulario de receta: `rendimiento_porciones` + lista de `recipe_items`
(ingrediente, cantidad, unidad, `merma_pct`, opcional/descontable).

### E.3 Tab "Receta" en `ProductoFormPage` — activación real
Se habilita el tab (hoy deshabilitado con tooltip). Muestra la receta
vigente del producto (si `tiene_receta = true`) con acceso directo a
editarla (misma pantalla de E.2, contextualizada al producto). Si
`tiene_receta = false`, el tab muestra un estado vacío con la acción de
activarlo (`PATCH /products/{id}`, `tiene_receta: true`) — **antes de
activarlo, si no hay ninguna receta vigente cargada, la UI debe advertir
que el producto no podrá venderse hasta cargar una** (consecuencia
directa del bloqueo 422 confirmado en `send_to_kitchen`, decisión ya
cerrada).

### E.4 Override de receta por variante — dentro de `ProductoVariantesTab`
**Verificado end-to-end antes de escribir esta especificación** (§F del
informe de verificación: el 422 rechazó correctamente una receta de otro
producto). El drawer de variante ya existente (Módulo 01: nombre, precio
override, SKU, estación override) agrega un selector opcional de receta
— **solo muestra recetas del mismo producto** en el selector (el backend
ya lo valida, pero el frontend no debe ni ofrecer una opción que sabe que
va a fallar). Si no se selecciona ninguna, la variante hereda la receta
del producto — comportamiento ya confirmado en `send_to_kitchen`.

### E.5 Stock por local
Dentro de la ficha de un ingrediente (o como tab de Ingredientes): tabla
con `location_id` (nombre resuelto vía `LocationContext`), `stock_actual`,
`costo_promedio_ponderado`, `stock_minimo`. **Stock negativo se muestra
con un indicador visual claro** (ej. color de alerta), no oculto ni
truncado en cero — coincide exactamente con el comportamiento verificado
del backend (`-1.0000` real, confirmado). Sin acción de edición directa
de `stock_actual` (no existe ese endpoint, y no debería — rompería la
cadena auditable).

### E.6 Movimientos / trazabilidad
Lista paginada de `inventory_movements`, filtros por ingrediente, local,
tipo, rango de fecha. Nombres resueltos (ingrediente, no solo id).
Muestra `stock_anterior`/`stock_posterior` de cada fila — es la
trazabilidad completa que pediste como principio rector del módulo,
verificada real en la prueba end-to-end.

### E.7 Cancelación con merma/devolución (extensión del Módulo 02)
Dentro del panel de orden (`OrdenPosPage`, Módulo 02): al cancelar un
ítem con `recipe_id` no nulo (es decir, que ya generó consumo real), el
`CancellationModal` ahora pide un paso adicional: elegir `Merma` o
`Devolución` (mapea a `inventory_disposition: "merma" |
"devolucion_venta"`, confirmado en el body real del backend), además del
motivo ya existente. Si el ítem no tiene `recipe_id` (nunca consumió
nada, o el producto no tiene receta), el modal se comporta exactamente
igual que antes — sin el paso nuevo.

---

## F. Estados

`recipes`: vigente (badge verde) vs. histórica (`vigente_hasta` no nulo,
badge gris, de solo lectura — nunca se edita una versión cerrada).
Stock: normal (verde/neutro) vs. negativo (alerta, ámbar/rojo).

---

## G. Errores y concurrencia

Mismo esquema ya establecido en todo el sistema. Casos nuevos de este
módulo:
- 422 al enviar a comanda un producto `tiene_receta=true` sin receta
  vigente: mostrar el `detail` real, con un enlace directo a "Cargar
  receta" para ese producto (no solo un error suelto).
- 422 al asignar `recipe_id` de otro producto a una variante: no debería
  ocurrir nunca desde la UI (el selector ya filtra), pero si ocurre por
  alguna carrera, mostrar el mensaje real.
- Ninguna operación de este módulo es optimista (mismo principio ya
  aplicado a Caja — es inventario real, no un dato decorativo).

---

## H. Mapeo Frontend → API (contratos verificados, no supuestos)

| Acción | Endpoint | Notas |
|---|---|---|
| CRUD unidades/ingredientes | `/units-of-measure`, `/ingredients` | Patrón estándar, company-scoped |
| Stock por ingrediente | `GET /ingredients/{id}/stocks` | Paginado, filtro `location_id` |
| Movimientos | `GET /inventory-movements` | Paginado, filtros `ingredient_id/location_id/tipo/fecha` |
| CRUD recetas | `/recipes` | `PATCH` versiona, no edita in-place |
| Override de variante | `PATCH /products/{id}/variants/{variant_id}` | Campo `recipe_id`, 422 si no pertenece al producto — **verificado real** |
| Activar receta en producto | `PATCH /products/{id}` | Campo `tiene_receta` — **verificado expuesto y funcional** |
| Envío a comanda con consumo | `POST .../send-to-kitchen` (Módulo 02) | 422 si no hay receta vigente — **verificado real** |
| Cancelación con disposición | `POST .../items/{id}/cancel` (Módulo 02) | Campo nuevo `inventory_disposition` |

---

## I. Decisión de navegación — la única real, para tu confirmación

¿"Recetas" es una pantalla propia del panel administrativo (junto a
Ingredientes/Unidades), o vive exclusivamente dentro del tab de cada
producto (sin listado global)? Recomiendo **pantalla propia** además del
tab — permite ver todas las recetas de la empresa de un vistazo (útil
para auditar cuáles productos no tienen receta cargada todavía), mientras
el tab del producto sigue siendo el atajo contextual del día a día.

---

## J. Performance

Sin polling — igual que Caja, son operaciones síncronas. Catálogo de
ingredientes cacheado igual que productos/categorías ya lo están en el
modo POS.

---

## K. Criterios de aceptación (representativos)

```
DADO un producto con tiene_receta=true y sin ninguna receta cargada
CUANDO se intenta enviar un ítem de ese producto a cocina desde el POS
ENTONCES el sistema muestra el error real del backend con un enlace a
  cargar la receta, no un error genérico.

DADO una variante de "Hamburguesa"
CUANDO se abre el selector de receta en su drawer de edición
ENTONCES solo aparecen recetas de "Hamburguesa" — nunca una de otro
  producto.

DADO un ingrediente con stock_actual negativo
CUANDO se visualiza en la pantalla de stock por local
ENTONCES se muestra con indicador visual de alerta, con el valor
  negativo real, nunca oculto ni en cero.

DADO un ítem de orden con recipe_id no nulo
CUANDO se cancela desde recibido en adelante
ENTONCES el modal pide elegir merma o devolución antes de confirmar.
```

---

## L. Estrategia de tests

Mismo estándar riguroso ya aplicado en los 3 módulos anteriores:
componentes con datos mockeados, hooks de mutación contra backend real,
permisos exhaustivos (`inventory.view` ausente para CAJERO/GARZÓN/COCINA,
presente para GERENTE/BODEGA), verificación de que el selector de receta
de variante nunca ofrece una receta de otro producto.

---

**CODE-READY: SÍ**, salvo tu confirmación de la única decisión de
navegación (§I). Con eso, autorizo el prompt del primer bloque a Codex.
