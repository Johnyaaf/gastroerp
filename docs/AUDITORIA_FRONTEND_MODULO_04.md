# GastroERP — Auditoría Frontend del Módulo 04: Recetas / Inventario

**Versión:** 0.1 — Auditoría pre-especificación. NO es Code-Ready.
**Depende de:** `10_MODULE_04_SPEC.md` v1.4 (backend, cerrado, 3 incrementos).

---

## 1. Estado real del frontend

Nada de este módulo tiene UI todavía. El único punto de contacto ya
existente es el tab **"Receta"** de `ProductoFormPage` (Módulo 01),
deshabilitado con tooltip *"Disponible cuando se implemente el Módulo de
Recetas"* — ese es el gancho que este frontend activa.

## 2. Estado real del backend — lo que existe y lo que no

**Existe y tiene endpoint:**
- `units_of_measure`, `ingredients` (company-scoped, CRUD estándar).
- `recipes`/`recipe_items` (CRUD versionado — editar cierra la versión
  vigente y crea una nueva).
- `send_to_kitchen` (Módulo 02, modificado): consume inventario real si
  `tiene_receta=true`, **422 si no hay receta vigente resoluble**
  (decisión ya confirmada).
- `cancel` (Módulo 02, modificado): acepta `inventory_disposition:
  "merma" | "devolucion_venta"` cuando el ítem ya generó consumo.

**No existe ningún endpoint para:**
- Ver el stock de un ingrediente por local (`ingredient_stocks` no tiene
  API — se crea implícitamente solo al consumir, nunca se lista).
- Ver el historial de movimientos de inventario (`inventory_movements`
  no tiene ningún `GET`).
- Ajustar stock manualmente o hacer un conteo físico
  (`inventory_counts` no existe en absoluto — categoría B, nunca
  construida).
- **Setear `product_variants.recipe_id`** (el override de receta por
  variante) — el campo existe en el schema y `send_to_kitchen` ya lo
  *lee*, pero ningún endpoint de creación/edición de variante lo acepta
  en el body. Es exactamente la deuda técnica que señalaste: nunca se
  probó end-to-end porque no hay forma de escribirlo.

## 3. Verificación técnica pendiente (para Codex, no decisión tuya)

**Confirmar el nombre real del segundo valor de `inventory_disposition`:**
el informe de Codex dice que el body acepta `"devolucion_venta"`, pero la
corrección que cerramos en `10_MODULE_04_SPEC.md v1.4` dice que el tipo
de movimiento real grabado es `AJUSTE_POSITIVO`, no `DEVOLUCION_VENTA` —
son cosas distintas. Necesito confirmar que el valor del **campo de la
API** se llama así por convención de la interfaz (lo que el usuario
"elige"), pero internamente sigue grabando `AJUSTE_POSITIVO` — si en
cambio el código literalmente graba un movimiento tipo `DEVOLUCION_VENTA`
en la base, es la misma ambigüedad que ya corregimos, solo que en el
código en vez de en el documento.

## 4. Gaps — clasificados

**BLOQUEANTE (no se puede construir la pantalla sin esto):**
- Vista de stock por local — sin `GET /ingredients/{id}/stocks` (o
  equivalente), no hay nada que consultar.
- Vista de movimientos/trazabilidad — sin `GET /inventory-movements`,
  no hay nada que listar.
- Override de receta por variante — sin un `PATCH` que acepte
  `recipe_id` en el body de variante, no se puede activar desde UI, con
  lo cual seguiría siendo deuda técnica después de este frontend también.

**NO bloqueante, categoría B ya diferida (conteo físico, ajustes
manuales):** correctamente fuera de alcance — nadie los pidió construir
en el backend todavía, no tiene sentido especificar frontend para algo
que no existe.

## 5. Decisión que necesito de vos antes de seguir

**No puedo escribir una especificación Code-Ready completa hoy** sin
elegir uno de estos dos caminos:

- **(a)** Autorizar primero un **Incremento 4 de backend** (acotado:
  los 2-3 endpoints de solo lectura que faltan — stock por ingrediente,
  listado de movimientos, y el `PATCH` de `recipe_id` en variante — sin
  tocar nada de lo ya construido), y recién después escribir el frontend
  completo tal como lo pediste (ingredientes, recetas, stock, movimientos,
  variant override probado end-to-end).
- **(b)** Escribir el frontend **ahora, parcial**: Ingredientes + Recetas
  (con override de variante) funcionan completos porque sus endpoints ya
  existen; Stock/Movimientos quedan como pantallas "no disponibles
  todavía" explícitas, no construidas a medias contra nada.

**Recomiendo (a).** Son 2-3 endpoints de solo lectura (bajo riesgo, no
tocan lógica de negocio ya probada) más un `PATCH` acotado — mucho más
barato que especificar y luego rehacer una pantalla de stock/movimientos
sin datos reales que mostrar. Y vos mismo pediste explícitamente probar
el override de variante end-to-end, que sin el `PATCH` nuevo sigue siendo
imposible.

¿Confirmas (a), o preferís (b)?
