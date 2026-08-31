/**
 * Tipos TypeScript alineados con las respuestas reales del backend
 * (backend/gastroerp/api/v1/*.py). No se inventan campos que la API no
 * devuelve.
 */

/**
 * Sobre de paginación server-side devuelto por todo endpoint de listado
 * (05_FRONTEND_MODULE_01_SPEC.md §10: limit/offset, no opcional).
 */
export interface Page<T> {
  items: T[]
  total: number
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface MeUser {
  id: string;
  nombre: string;
  email: string;
  activo: boolean;
}

export interface MeCompany {
  id: string;
  razon_social: string;
}

export interface MeRole {
  id: string;
  code: string;
  nombre: string;
}

export interface MeLocation {
  id: string;
  nombre: string;
}

export interface MeResponse {
  user: MeUser;
  company: MeCompany;
  role: MeRole;
  locations: MeLocation[];
  is_admin: boolean;
  permissions: string[];
}

export interface CompanyResponse {
  id: string;
  razon_social: string;
  rut: string;
  nombre_comercial: string | null;
  plan: string;
  activo: boolean;
}

export interface LocationResponse {
  id: string;
  company_id: string;
  nombre: string;
  direccion: string | null;
  moneda: string;
  zona_horaria: string;
  activo: boolean;
}

export interface UserResponse {
  id: string;
  company_id: string;
  role_id: string;
  email: string;
  nombre: string;
  activo: boolean;
  location_ids: string[];
}

export interface RoleResponse {
  id: string;
  company_id: string;
  code: string;
  nombre: string;
}

export interface CategoryResponse {
  id: string;
  company_id: string;
  parent_id: string | null;
  nombre: string;
  orden: number;
  activo: boolean;
}

export interface ProductResponse {
  id: string;
  company_id: string;
  category_id: string;
  kitchen_station_id: string | null;
  nombre: string;
  sku: string;
  precio_venta: string;
  tiene_receta: boolean;
  requiere_preparacion: boolean;
  activo: boolean;
  disponible: boolean;
}

export interface TableResponse {
  id: string;
  location_id: string;
  numero: number;
  nombre: string | null;
  zona: string | null;
  capacidad: number;
  posicion_x: string | null;
  posicion_y: string | null;
  estado: string;
  activo: boolean;
}

export interface KitchenStationResponse {
  id: string;
  location_id: string;
  nombre: string;
  activo: boolean;
}

export interface PaymentMethodResponse {
  id: string;
  company_id: string;
  nombre: string;
  tipo: string;
  activo: boolean;
}

export interface PosTerminalResponse {
  id: string;
  location_id: string;
  nombre: string;
  proveedor: string | null;
  codigo_comercio: string | null;
  activo: boolean;
}

export interface CashRegisterResponse {
  id: string;
  company_id: string;
  location_id: string;
  nombre: string;
  activo: boolean;
}

export interface CashMovementResponse {
  id: string;
  cash_session_id: string;
  tipo: string;
  monto: string;
  motivo: string;
  usuario_id: string;
  created_at: string;
}

export interface CashSessionResponse {
  id: string;
  cash_register_id: string;
  usuario_apertura_id: string;
  fondo_inicial: string;
  abierta_en: string;
  cerrada_en: string | null;
  usuario_cierre_id: string | null;
  efectivo_esperado: string | null;
  efectivo_contado: string | null;
  diferencia: string | null;
  estado: string;
}

export interface CancellationReasonResponse {
  id: string;
  codigo: string;
  nombre: string;
}

export interface ModifierGroupResponse {
  id: string;
  company_id: string;
  nombre: string;
  tipo_seleccion: string;
  obligatorio: boolean;
  min_selecciones: number;
  max_selecciones: number;
  activo: boolean;
}

export interface ModifierResponse {
  id: string;
  modifier_group_id: string;
  nombre: string;
  precio_adicional: string;
  ingredient_id: string | null;
  cantidad_ingrediente: string | null;
  activo: boolean;
}

/** `recipe_id` (10_MODULE_04_SPEC.md v1.5 §K.4, Incremento 4 del backend —
 * verificado end-to-end real): override opcional de receta por variante.
 * `null` = hereda la receta vigente del producto. */
export interface ProductVariantResponse {
  id: string;
  product_id: string;
  nombre: string;
  precio_venta_override: string | null;
  sku: string | null;
  kitchen_station_id: string | null;
  recipe_id: string | null;
  activo: boolean;
}

export interface UnitOfMeasureResponse {
  id: string;
  company_id: string;
  nombre: string;
  activo: boolean;
}

/** Company-scoped desde 10_MODULE_04_SPEC.md v1.3 (corrección post-
 * Incremento 2 del backend) — sin `location_id`, sin campos de stock
 * (esos viven en `ingredient_stocks`, fuera de alcance de este bloque). */
export interface IngredientResponse {
  id: string;
  company_id: string;
  nombre: string;
  unit_of_measure_id: string;
  activo: boolean;
}

export interface RecipeItemResponse {
  id: string;
  ingredient_id: string;
  cantidad: string;
  unit_of_measure_id: string;
  merma_pct: string;
  es_opcional: boolean;
  es_descontable: boolean;
}

/** `vigente_hasta === null` = versión vigente; no nulo = versión histórica,
 * de solo lectura (10_MODULE_04_SPEC.md §E). `items` siempre viene anidado,
 * tanto en el listado como en la respuesta de crear/editar (verificado
 * contra el OpenAPI real). */
export interface RecipeResponse {
  id: string;
  product_id: string;
  version: number;
  vigente_desde: string;
  vigente_hasta: string | null;
  rendimiento_porciones: number;
  items: RecipeItemResponse[];
}

/** `GET /ingredients/{id}/stocks` (10_MODULE_04_SPEC.md v1.5 §K.4, verificado
 * contra el OpenAPI real, Bloque 3 del frontend): stock físico por local de
 * un ingrediente. Sin acción de edición directa — no existe ese endpoint a
 * propósito (rompería la cadena auditable, §A). */
export interface IngredientStockResponse {
  id: string;
  ingredient_id: string;
  location_id: string;
  stock_actual: string;
  costo_promedio_ponderado: string;
  stock_minimo: string;
}

/** `GET /inventory-movements` — solo lectura, insert-only en el backend.
 * `ingredient_stock_id` es la ÚNICA referencia al origen de la fila (no
 * trae `ingredient_id`/`location_id` propios) — ver el gap documentado en
 * `MovimientosInventarioPage.tsx` sobre cómo se resuelve (o no) el nombre
 * del ingrediente/local en cada fila. */
export interface InventoryMovementResponse {
  id: string;
  ingredient_stock_id: string;
  tipo: string;
  order_item_id: string | null;
  purchase_receipt_item_id: string | null;
  inventory_count_item_id: string | null;
  cancellation_reason_id: string | null;
  movimiento_reversa_de_id: string | null;
  cantidad: string;
  costo_unitario: string;
  stock_anterior: string;
  stock_posterior: string;
  usuario_id: string;
  observacion: string | null;
  created_at: string;
}

export interface ProductModifierResponse {
  id: string;
  product_id: string;
  product_variant_id: string | null;
  modifier_group_id: string;
}

export interface OrderItemModifierResponse {
  modifier_id: string;
  precio_adicional: string;
}

export interface OrderItemResponse {
  id: string;
  order_id: string;
  product_id: string;
  product_variant_id: string | null;
  cantidad: string;
  precio_unitario: string;
  estado: string;
  recipe_id: string | null;
  cancellation_reason_id: string | null;
  cancelacion_detalle: string | null;
  comentario: string | null;
  modifiers: OrderItemModifierResponse[];
  enviado_a_cocina_en: string | null;
  en_preparacion_en: string | null;
  listo_en: string | null;
  entregado_en: string | null;
  cancelado_en: string | null;
  created_at: string;
  updated_at: string;
}

export interface OrderResponse {
  id: string;
  company_id: string;
  location_id: string;
  table_id: string | null;
  tipo: string;
  numero_diario: number;
  estado_servicio: string;
  usuario_id: string;
  total: string;
  descuento_total: string;
  propina_total: string;
  cancellation_reason_id: string | null;
  cancelacion_detalle: string | null;
  anulada_en: string | null;
  anulada_por: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaymentResponse {
  id: string;
  order_id: string;
  cash_session_id: string;
  payment_method_id: string;
  pos_terminal_id: string | null;
  usuario_id: string;
  monto: string;
  monto_recibido: string | null;
  vuelto: string | null;
  propina: string;
  numero_operacion: string | null;
  codigo_autorizacion: string | null;
  referencia_transferencia: string | null;
  cancellation_reason_id: string | null;
  cancelacion_detalle: string | null;
  anulado: boolean;
  anulado_en: string | null;
  anulado_por: string | null;
  created_at: string;
  updated_at: string;
}

/** Solo POST /orders, POST /orders/{id}/cancel y GET /orders/{id} devuelven
 * esta forma (con items[] anidados) — GET /orders (listado) devuelve
 * OrderResponse liviano, sin items (06_MODULE_02_SPEC.md §H, verificado).
 * `payments[]` (08_MODULE_03_CAJA_SPEC.md v1.5 §H, Bloque 2 del frontend de
 * Caja): siempre presente, lista vacía si no hay pagos, nunca omitido —
 * mismo criterio que `items`. */
export interface OrderDetailResponse extends OrderResponse {
  items: OrderItemResponse[];
  payments: PaymentResponse[];
}

/** `GET/POST/PATCH /suppliers` (12_MODULE_05_SPEC.md v1.2 §D; Módulo 05
 * frontend Bloque 1). `rut` usa el mismo dígito verificador módulo 11 que
 * `CompanyResponse.rut` — sin `UNIQUE` a propósito, no está especificado
 * (ver informe de entrega del backend, Incremento 1). */
export interface SupplierResponse {
  id: string;
  company_id: string;
  nombre: string;
  rut: string;
  condiciones_pago: string | null;
  activo: boolean;
}

/** `GET /purchase-orders` (12_MODULE_05_SPEC.md v1.2 §D; verificado contra
 * el OpenAPI real, Módulo 05 frontend Bloque 2): NUNCA trae cantidad
 * recibida acumulada — solo lo pedido/estimado. El progreso pedido vs.
 * recibido se calcula en el cliente cruzando `PurchaseResponse`/
 * `PurchaseReceiptItemResponse` (§13_FRONTEND_MODULE_05_SPEC.md §M punto 1,
 * ver `src/lib/purchaseOrderProgress.ts`). */
export interface PurchaseItemResponse {
  id: string;
  purchase_order_id: string;
  ingredient_id: string;
  cantidad_pedida: string;
  costo_unitario_estimado: string;
}

export interface PurchaseOrderResponse {
  id: string;
  company_id: string;
  location_id: string;
  supplier_id: string;
  usuario_id: string;
  estado: string;
  fecha: string;
  created_at: string;
  updated_at: string;
}

/** Solo `GET /purchase-orders/{id}` devuelve esta forma (con `items[]`
 * anidados) — `GET /purchase-orders` (listado) devuelve
 * `PurchaseOrderResponse` liviano, sin items (verificado contra el OpenAPI
 * real). */
export interface PurchaseOrderDetailResponse extends PurchaseOrderResponse {
  items: PurchaseItemResponse[];
}

/** `GET /purchases`/`GET /purchases/{id}` (12_MODULE_05_SPEC.md v1.2 §D;
 * verificado contra el OpenAPI real, Bloque 2). `ingredient_id` crudo, sin
 * nombre resuelto — igual que el resto del módulo (§M punto 2). */
export interface PurchaseReceiptItemResponse {
  id: string;
  purchase_id: string;
  ingredient_id: string;
  cantidad_recibida: string;
  costo_unitario_real: string;
  cantidad_devuelta: string;
}

export interface PurchaseResponse {
  id: string;
  purchase_order_id: string | null;
  company_id: string;
  location_id: string;
  supplier_id: string;
  usuario_id: string;
  fecha: string;
  numero_documento: string | null;
  created_at: string;
  updated_at: string;
}

/** Solo `GET /purchases/{id}` devuelve esta forma (con `items[]`
 * anidados) — `GET /purchases` (listado) devuelve `PurchaseResponse`
 * liviano, sin items (verificado contra el OpenAPI real: es la razón por
 * la que el progreso pedido/recibido necesita un fetch por cada `purchase`
 * vinculada a la orden, no alcanza con el listado). */
export interface PurchaseDetailResponse extends PurchaseResponse {
  items: PurchaseReceiptItemResponse[];
}
