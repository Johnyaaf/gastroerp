/**
 * Lecturas mínimas usadas por el Dashboard de configuración (Incremento 1 de
 * frontend). Cada función mapea 1:1 a un endpoint real que ya existe en el
 * backend — no se inventa ninguno. Si el usuario no tiene el permiso
 * correspondiente, el backend responde 403 y el caller decide cómo tratarlo
 * (el Dashboard las trata como "sección no disponible para tu rol").
 *
 * Todo endpoint de listado responde el sobre `Page<T>` (`items`/`total`) con
 * paginación server-side real (05_FRONTEND_MODULE_01_SPEC.md §10: limit/offset,
 * no opcional). `ListParams` es opcional en cada función — si se omite, el
 * backend aplica su límite por defecto (50).
 */
import { apiRequest } from './client'
import type {
  CancellationReasonResponse,
  CashMovementResponse,
  CashRegisterResponse,
  CashSessionResponse,
  CategoryResponse,
  CompanyResponse,
  IngredientResponse,
  IngredientStockResponse,
  InventoryMovementResponse,
  KitchenStationResponse,
  LocationResponse,
  ModifierGroupResponse,
  ModifierResponse,
  OrderDetailResponse,
  OrderItemResponse,
  OrderResponse,
  Page,
  PaymentMethodResponse,
  PaymentResponse,
  PosTerminalResponse,
  ProductModifierResponse,
  ProductResponse,
  ProductVariantResponse,
  PurchaseDetailResponse,
  PurchaseOrderDetailResponse,
  PurchaseOrderResponse,
  PurchaseReceiptItemResponse,
  PurchaseResponse,
  RecipeResponse,
  RoleResponse,
  SupplierResponse,
  TableResponse,
  UnitOfMeasureResponse,
  UserResponse,
} from './types'
import type { OrderServiceState } from '@/lib/orderStates'

export interface ListParams {
  limit?: number
  offset?: number
}

function withQuery(path: string, params?: object): string {
  if (!params) return path
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params) as [string, string | number | boolean | undefined][]) {
    if (value !== undefined) search.set(key, String(value))
  }
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export const getCompany = (): Promise<CompanyResponse> => apiRequest('/company')

export interface UpdateCompanyPayload {
  razon_social?: string
  rut?: string
  nombre_comercial?: string | null
  activo?: boolean
}

export const updateCompany = (payload: UpdateCompanyPayload): Promise<CompanyResponse> =>
  apiRequest('/company', { method: 'PATCH', body: payload })

export interface ListLocationsParams extends ListParams {
  /** Filtro real de GET /locations (04_MODULE_01_SPEC.md §D.3: "Filtros: por estado"). */
  activo?: boolean
}

export const listLocations = (params?: ListLocationsParams): Promise<Page<LocationResponse>> =>
  apiRequest(withQuery('/locations', params))

export interface CreateLocationPayload {
  nombre: string
  direccion?: string | null
  moneda?: string
  zona_horaria?: string
}

export interface UpdateLocationPayload {
  nombre?: string
  direccion?: string | null
  moneda?: string
  zona_horaria?: string
}

export const createLocation = (payload: CreateLocationPayload): Promise<LocationResponse> =>
  apiRequest('/locations', { method: 'POST', body: payload })

export const updateLocation = (id: string, payload: UpdateLocationPayload): Promise<LocationResponse> =>
  apiRequest(`/locations/${id}`, { method: 'PATCH', body: payload })

export const deactivateLocation = (id: string): Promise<LocationResponse> =>
  apiRequest(`/locations/${id}/deactivate`, { method: 'POST' })

export const activateLocation = (id: string): Promise<LocationResponse> =>
  apiRequest(`/locations/${id}/activate`, { method: 'POST' })

export const listUsers = (params?: ListParams): Promise<Page<UserResponse>> =>
  apiRequest(withQuery('/users', params))

export const getUser = (id: string): Promise<UserResponse> => apiRequest(`/users/${id}`)

export interface CreateUserPayload {
  nombre: string
  email: string
  password: string
  role_id: string
  location_ids: string[]
}

export interface UpdateUserPayload {
  nombre?: string
  role_id?: string
  location_ids?: string[]
}

export const createUser = (payload: CreateUserPayload): Promise<UserResponse> =>
  apiRequest('/users', { method: 'POST', body: payload })

export const updateUser = (id: string, payload: UpdateUserPayload): Promise<UserResponse> =>
  apiRequest(`/users/${id}`, { method: 'PATCH', body: payload })

export const deactivateUser = (id: string): Promise<UserResponse> =>
  apiRequest(`/users/${id}/deactivate`, { method: 'POST' })

export const activateUser = (id: string): Promise<UserResponse> =>
  apiRequest(`/users/${id}/activate`, { method: 'POST' })

export const resetUserPassword = (id: string, newPassword: string): Promise<void> =>
  apiRequest(`/users/${id}/reset-password`, { method: 'POST', body: { new_password: newPassword } })

export const listRoles = (params?: ListParams): Promise<Page<RoleResponse>> =>
  apiRequest(withQuery('/roles', params))

export interface RolePermissions {
  permissions: string[]
}

export const getRolePermissions = (roleId: string): Promise<RolePermissions> =>
  apiRequest(`/roles/${roleId}/permissions`)

export const updateRolePermissions = (roleId: string, permissions: string[]): Promise<RolePermissions> =>
  apiRequest(`/roles/${roleId}/permissions`, { method: 'PATCH', body: { permissions } })

export const listCategories = (params?: ListParams): Promise<Page<CategoryResponse>> =>
  apiRequest(withQuery('/categories', params))

export interface CreateCategoryPayload {
  nombre: string
  parent_id?: string | null
  orden?: number
}

export interface UpdateCategoryPayload {
  nombre?: string
  parent_id?: string | null
  orden?: number
}

export const createCategory = (payload: CreateCategoryPayload): Promise<CategoryResponse> =>
  apiRequest('/categories', { method: 'POST', body: payload })

export const updateCategory = (id: string, payload: UpdateCategoryPayload): Promise<CategoryResponse> =>
  apiRequest(`/categories/${id}`, { method: 'PATCH', body: payload })

export const deactivateCategory = (id: string): Promise<CategoryResponse> =>
  apiRequest(`/categories/${id}/deactivate`, { method: 'POST' })

export const activateCategory = (id: string): Promise<CategoryResponse> =>
  apiRequest(`/categories/${id}/activate`, { method: 'POST' })

export interface ListProductsParams extends ListParams {
  /** Único filtro real que soporta GET /products server-side — estación,
   * disponibilidad y estado se filtran en el cliente (ver informe). */
  category_id?: string
}

export const listProducts = (params?: ListProductsParams): Promise<Page<ProductResponse>> =>
  apiRequest(withQuery('/products', params))

export const getProduct = (id: string): Promise<ProductResponse> => apiRequest(`/products/${id}`)

export interface CreateProductPayload {
  nombre: string
  sku: string
  category_id: string
  precio_venta: string
  kitchen_station_id?: string | null
  requiere_preparacion?: boolean
  tiene_receta?: boolean
}

export interface UpdateProductPayload {
  nombre?: string
  sku?: string
  category_id?: string
  precio_venta?: string
  kitchen_station_id?: string | null
  requiere_preparacion?: boolean
  tiene_receta?: boolean
}

export const createProduct = (payload: CreateProductPayload): Promise<ProductResponse> =>
  apiRequest('/products', { method: 'POST', body: payload })

export const updateProduct = (id: string, payload: UpdateProductPayload): Promise<ProductResponse> =>
  apiRequest(`/products/${id}`, { method: 'PATCH', body: payload })

export const activateProduct = (id: string): Promise<ProductResponse> =>
  apiRequest(`/products/${id}/activate`, { method: 'POST' })

export const deactivateProduct = (id: string): Promise<ProductResponse> =>
  apiRequest(`/products/${id}/deactivate`, { method: 'POST' })

/** Sin auditoría a propósito (04_MODULE_01_SPEC.md §J): acción operativa de alta frecuencia. */
export const toggleProductAvailability = (id: string): Promise<ProductResponse> =>
  apiRequest(`/products/${id}/toggle-availability`, { method: 'POST' })

export const listProductVariants = (
  productId: string,
  params?: ListParams,
): Promise<Page<ProductVariantResponse>> => apiRequest(withQuery(`/products/${productId}/variants`, params))

export interface CreateProductVariantPayload {
  nombre: string
  precio_venta_override?: string | null
  sku?: string | null
  kitchen_station_id?: string | null
}

/** `recipe_id` (10_MODULE_04_SPEC.md v1.5 §K.4, verificado contra el OpenAPI
 * real y end-to-end antes de wirear, Bloque 2 del frontend): override
 * opcional de receta por variante — 422 si la receta no pertenece al
 * producto de esta variante (validado por el backend; el frontend además
 * nunca ofrece esa opción en el selector, ver `ProductoVariantesTab`). */
export interface UpdateProductVariantPayload {
  nombre?: string
  precio_venta_override?: string | null
  sku?: string | null
  kitchen_station_id?: string | null
  recipe_id?: string | null
}

export const createProductVariant = (
  productId: string,
  payload: CreateProductVariantPayload,
): Promise<ProductVariantResponse> =>
  apiRequest(`/products/${productId}/variants`, { method: 'POST', body: payload })

export const updateProductVariant = (
  productId: string,
  variantId: string,
  payload: UpdateProductVariantPayload,
): Promise<ProductVariantResponse> =>
  apiRequest(`/products/${productId}/variants/${variantId}`, { method: 'PATCH', body: payload })

/** DELETE físico real, no soft-delete (deuda técnica documentada en el backend: `order_items` todavía no existe). */
export const deleteProductVariant = (productId: string, variantId: string): Promise<void> =>
  apiRequest(`/products/${productId}/variants/${variantId}`, { method: 'DELETE' })

/** Array plano, no `Page<T>` — mismo patrón de excepción que /cancellation-reasons (ver informe). */
export const listProductModifierGroups = (productId: string): Promise<ProductModifierResponse[]> =>
  apiRequest(`/products/${productId}/modifier-groups`)

export const attachModifierGroup = (
  productId: string,
  modifierGroupId: string,
): Promise<ProductModifierResponse> =>
  apiRequest(`/products/${productId}/modifier-groups`, {
    method: 'POST',
    body: { modifier_group_id: modifierGroupId, product_variant_id: null },
  })

export const detachModifierGroup = (productId: string, associationId: string): Promise<void> =>
  apiRequest(`/products/${productId}/modifier-groups/${associationId}`, { method: 'DELETE' })

export const listModifierGroups = (params?: ListParams): Promise<Page<ModifierGroupResponse>> =>
  apiRequest(withQuery('/modifier-groups', params))

export interface CreateModifierGroupPayload {
  nombre: string
  tipo_seleccion: string
  obligatorio?: boolean
  min_selecciones?: number
  max_selecciones?: number
}

export interface UpdateModifierGroupPayload {
  nombre?: string
  tipo_seleccion?: string
  obligatorio?: boolean
  min_selecciones?: number
  max_selecciones?: number
}

export const createModifierGroup = (payload: CreateModifierGroupPayload): Promise<ModifierGroupResponse> =>
  apiRequest('/modifier-groups', { method: 'POST', body: payload })

export const updateModifierGroup = (
  id: string,
  payload: UpdateModifierGroupPayload,
): Promise<ModifierGroupResponse> => apiRequest(`/modifier-groups/${id}`, { method: 'PATCH', body: payload })

export const deactivateModifierGroup = (id: string): Promise<ModifierGroupResponse> =>
  apiRequest(`/modifier-groups/${id}/deactivate`, { method: 'POST' })

export const activateModifierGroup = (id: string): Promise<ModifierGroupResponse> =>
  apiRequest(`/modifier-groups/${id}/activate`, { method: 'POST' })

export const listModifiers = (groupId: string, params?: ListParams): Promise<Page<ModifierResponse>> =>
  apiRequest(withQuery(`/modifier-groups/${groupId}/modifiers`, params))

export interface CreateModifierPayload {
  nombre: string
  precio_adicional?: string
}

export interface UpdateModifierPayload {
  nombre?: string
  precio_adicional?: string
}

export const createModifier = (
  groupId: string,
  payload: CreateModifierPayload,
): Promise<ModifierResponse> =>
  apiRequest(`/modifier-groups/${groupId}/modifiers`, { method: 'POST', body: payload })

export const updateModifier = (
  groupId: string,
  modifierId: string,
  payload: UpdateModifierPayload,
): Promise<ModifierResponse> =>
  apiRequest(`/modifier-groups/${groupId}/modifiers/${modifierId}`, { method: 'PATCH', body: payload })

export const deactivateModifier = (groupId: string, modifierId: string): Promise<ModifierResponse> =>
  apiRequest(`/modifier-groups/${groupId}/modifiers/${modifierId}/deactivate`, { method: 'POST' })

export const activateModifier = (groupId: string, modifierId: string): Promise<ModifierResponse> =>
  apiRequest(`/modifier-groups/${groupId}/modifiers/${modifierId}/activate`, { method: 'POST' })

export interface ListTablesParams extends ListParams {
  location_id?: string
}

export const listTables = (params?: ListTablesParams): Promise<Page<TableResponse>> =>
  apiRequest(withQuery('/tables', params))

export interface CreateTablePayload {
  location_id: string
  numero: number
  capacidad: number
  nombre?: string | null
  zona?: string | null
  posicion_x?: number | null
  posicion_y?: number | null
}

export interface UpdateTablePayload {
  numero?: number
  capacidad?: number
  nombre?: string | null
  zona?: string | null
  posicion_x?: number | null
  posicion_y?: number | null
}

export const createTable = (payload: CreateTablePayload): Promise<TableResponse> =>
  apiRequest('/tables', { method: 'POST', body: payload })

export const updateTable = (id: string, payload: UpdateTablePayload): Promise<TableResponse> =>
  apiRequest(`/tables/${id}`, { method: 'PATCH', body: payload })

export const deactivateTable = (id: string): Promise<TableResponse> =>
  apiRequest(`/tables/${id}/deactivate`, { method: 'POST' })

export const activateTable = (id: string): Promise<TableResponse> =>
  apiRequest(`/tables/${id}/activate`, { method: 'POST' })

export interface ListKitchenStationsParams extends ListParams {
  location_id?: string
}

export const listKitchenStations = (
  params?: ListKitchenStationsParams,
): Promise<Page<KitchenStationResponse>> => apiRequest(withQuery('/kitchen-stations', params))

export interface CreateKitchenStationPayload {
  location_id: string
  nombre: string
}

export interface UpdateKitchenStationPayload {
  nombre?: string
  /** Único mecanismo real de (des)activación de estaciones: no existe endpoint dedicado (ver informe). */
  activo?: boolean
}

export const createKitchenStation = (
  payload: CreateKitchenStationPayload,
): Promise<KitchenStationResponse> => apiRequest('/kitchen-stations', { method: 'POST', body: payload })

export const updateKitchenStation = (
  id: string,
  payload: UpdateKitchenStationPayload,
): Promise<KitchenStationResponse> =>
  apiRequest(`/kitchen-stations/${id}`, { method: 'PATCH', body: payload })

export const listPaymentMethods = (params?: ListParams): Promise<Page<PaymentMethodResponse>> =>
  apiRequest(withQuery('/payment-methods', params))

export interface CreatePaymentMethodPayload {
  nombre: string
  tipo: string
}

export interface UpdatePaymentMethodPayload {
  nombre?: string
  tipo?: string
}

export const createPaymentMethod = (payload: CreatePaymentMethodPayload): Promise<PaymentMethodResponse> =>
  apiRequest('/payment-methods', { method: 'POST', body: payload })

export const updatePaymentMethod = (
  id: string,
  payload: UpdatePaymentMethodPayload,
): Promise<PaymentMethodResponse> => apiRequest(`/payment-methods/${id}`, { method: 'PATCH', body: payload })

export const deactivatePaymentMethod = (id: string): Promise<PaymentMethodResponse> =>
  apiRequest(`/payment-methods/${id}/deactivate`, { method: 'POST' })

export const activatePaymentMethod = (id: string): Promise<PaymentMethodResponse> =>
  apiRequest(`/payment-methods/${id}/activate`, { method: 'POST' })

export interface ListPosTerminalsParams extends ListParams {
  location_id?: string
}

export const listPosTerminals = (params?: ListPosTerminalsParams): Promise<Page<PosTerminalResponse>> =>
  apiRequest(withQuery('/pos-terminals', params))

export interface CreatePosTerminalPayload {
  location_id: string
  nombre: string
  proveedor?: string | null
  codigo_comercio?: string | null
}

export interface UpdatePosTerminalPayload {
  nombre?: string
  proveedor?: string | null
  codigo_comercio?: string | null
}

export const createPosTerminal = (payload: CreatePosTerminalPayload): Promise<PosTerminalResponse> =>
  apiRequest('/pos-terminals', { method: 'POST', body: payload })

export const updatePosTerminal = (
  id: string,
  payload: UpdatePosTerminalPayload,
): Promise<PosTerminalResponse> => apiRequest(`/pos-terminals/${id}`, { method: 'PATCH', body: payload })

export const deactivatePosTerminal = (id: string): Promise<PosTerminalResponse> =>
  apiRequest(`/pos-terminals/${id}/deactivate`, { method: 'POST' })

export const activatePosTerminal = (id: string): Promise<PosTerminalResponse> =>
  apiRequest(`/pos-terminals/${id}/activate`, { method: 'POST' })

export interface ListCashRegistersParams extends ListParams {
  location_id?: string
}

export const listCashRegisters = (params?: ListCashRegistersParams): Promise<Page<CashRegisterResponse>> =>
  apiRequest(withQuery('/cash-registers', params))

export interface CreateCashRegisterPayload {
  location_id: string
  nombre: string
}

export interface UpdateCashRegisterPayload {
  nombre?: string
}

export const createCashRegister = (payload: CreateCashRegisterPayload): Promise<CashRegisterResponse> =>
  apiRequest('/cash-registers', { method: 'POST', body: payload })

export const updateCashRegister = (
  id: string,
  payload: UpdateCashRegisterPayload,
): Promise<CashRegisterResponse> => apiRequest(`/cash-registers/${id}`, { method: 'PATCH', body: payload })

export const deactivateCashRegister = (id: string): Promise<CashRegisterResponse> =>
  apiRequest(`/cash-registers/${id}/deactivate`, { method: 'POST' })

export const activateCashRegister = (id: string): Promise<CashRegisterResponse> =>
  apiRequest(`/cash-registers/${id}/activate`, { method: 'POST' })

export interface ListCashSessionsParams extends ListParams {
  cash_register_id?: string
  location_id?: string
  estado?: string
}

export const listCashSessions = (params?: ListCashSessionsParams): Promise<Page<CashSessionResponse>> =>
  apiRequest(withQuery('/cash-sessions', params))

export interface OpenCashSessionPayload {
  cash_register_id: string
  fondo_inicial: string
}

export const openCashSession = (payload: OpenCashSessionPayload): Promise<CashSessionResponse> =>
  apiRequest('/cash-sessions', { method: 'POST', body: payload })

/** Desglose de pagos del turno (08_MODULE_03_CAJA_SPEC.md §H, Bloque 3):
 * lista plana paginada — sin agregado server-side (propina/total por medio
 * se suman client-side, decisión explícita ya documentada, §7.6). */
export const listCashSessionPayments = (
  cashSessionId: string,
  params?: ListParams,
): Promise<Page<PaymentResponse>> => apiRequest(withQuery(`/cash-sessions/${cashSessionId}/payments`, params))

export const listCashMovements = (
  cashSessionId: string,
  params?: ListParams,
): Promise<Page<CashMovementResponse>> =>
  apiRequest(withQuery(`/cash-sessions/${cashSessionId}/movements`, params))

export interface CreateCashMovementPayload {
  tipo: 'ingreso' | 'egreso' | 'retiro'
  monto: string
  motivo: string
}

export const createCashMovement = (
  cashSessionId: string,
  payload: CreateCashMovementPayload,
): Promise<CashMovementResponse> =>
  apiRequest(`/cash-sessions/${cashSessionId}/movements`, { method: 'POST', body: payload })

export interface CloseCashSessionPayload {
  efectivo_contado: string
}

/** `efectivo_esperado`/`diferencia` siempre calculados por el backend
 * (§F.7) — nunca por el cliente; acá solo se envía `efectivo_contado`. */
export const closeCashSession = (
  cashSessionId: string,
  payload: CloseCashSessionPayload,
): Promise<CashSessionResponse> =>
  apiRequest(`/cash-sessions/${cashSessionId}/close`, { method: 'POST', body: payload })

/**
 * GET /cancellation-reasons devuelve un array plano, no el sobre `Page<T>`
 * — única excepción real a la convención de paginación del proyecto,
 * consistente con ser un catálogo de sistema de 4 filas fijas que nunca
 * necesitará paginarse (ver informe).
 */
export const listCancellationReasons = (): Promise<CancellationReasonResponse[]> =>
  apiRequest('/cancellation-reasons')

// --------------------------------------------------------------------------
// Recetas / Inventario (Módulo 04 — 10_MODULE_04_SPEC.md v1.6, contratos
// verificados contra el OpenAPI real antes de wirear, Bloque 1 del frontend)
// --------------------------------------------------------------------------

export const listUnitsOfMeasure = (params?: ListParams): Promise<Page<UnitOfMeasureResponse>> =>
  apiRequest(withQuery('/units-of-measure', params))

export interface CreateUnitOfMeasurePayload {
  nombre: string
}

export interface UpdateUnitOfMeasurePayload {
  nombre?: string
}

export const createUnitOfMeasure = (
  payload: CreateUnitOfMeasurePayload,
): Promise<UnitOfMeasureResponse> => apiRequest('/units-of-measure', { method: 'POST', body: payload })

export const updateUnitOfMeasure = (
  id: string,
  payload: UpdateUnitOfMeasurePayload,
): Promise<UnitOfMeasureResponse> =>
  apiRequest(`/units-of-measure/${id}`, { method: 'PATCH', body: payload })

/** Sin GET de detalle individual (verificado contra el OpenAPI real: solo
 * existen GET de listado y PATCH) — no hace falta, el drawer de edición
 * reutiliza la fila ya cargada en la tabla, mismo patrón que el resto de
 * los catálogos simples del Módulo 01. */
export const deactivateUnitOfMeasure = (id: string): Promise<UnitOfMeasureResponse> =>
  apiRequest(`/units-of-measure/${id}/deactivate`, { method: 'POST' })

export const activateUnitOfMeasure = (id: string): Promise<UnitOfMeasureResponse> =>
  apiRequest(`/units-of-measure/${id}/activate`, { method: 'POST' })

/** Company-scoped (10_MODULE_04_SPEC.md v1.3, corrección post-Incremento 2
 * del backend) — sin filtro `location_id`, no aplica. */
export const listIngredients = (params?: ListParams): Promise<Page<IngredientResponse>> =>
  apiRequest(withQuery('/ingredients', params))

export interface CreateIngredientPayload {
  nombre: string
  unit_of_measure_id: string
}

export interface UpdateIngredientPayload {
  nombre?: string
  unit_of_measure_id?: string
}

export const createIngredient = (payload: CreateIngredientPayload): Promise<IngredientResponse> =>
  apiRequest('/ingredients', { method: 'POST', body: payload })

export const updateIngredient = (
  id: string,
  payload: UpdateIngredientPayload,
): Promise<IngredientResponse> => apiRequest(`/ingredients/${id}`, { method: 'PATCH', body: payload })

export const deactivateIngredient = (id: string): Promise<IngredientResponse> =>
  apiRequest(`/ingredients/${id}/deactivate`, { method: 'POST' })

export const activateIngredient = (id: string): Promise<IngredientResponse> =>
  apiRequest(`/ingredients/${id}/activate`, { method: 'POST' })

export interface ListRecipesParams extends ListParams {
  product_id?: string
  /** Default del backend: false (solo vigentes). */
  incluir_historial?: boolean
}

export const listRecipes = (params?: ListRecipesParams): Promise<Page<RecipeResponse>> =>
  apiRequest(withQuery('/recipes', params))

export interface RecipeItemPayload {
  ingredient_id: string
  cantidad: string
  unit_of_measure_id: string
  merma_pct?: string
  es_opcional?: boolean
  es_descontable?: boolean
}

export interface CreateRecipePayload {
  product_id: string
  rendimiento_porciones: number
  items: RecipeItemPayload[]
}

/** Sin `product_id`: PATCH /recipes/{id} nunca edita in-place, cierra la
 * versión vigente (`vigente_hasta = ahora`) y crea una versión nueva con
 * estos datos para el MISMO producto (10_MODULE_04_SPEC.md §E) — por eso
 * la forma del payload es idéntica a crear, salvo el producto (implícito
 * en `id`, no se reenvía). */
export interface UpdateRecipePayload {
  rendimiento_porciones: number
  items: RecipeItemPayload[]
}

export const createRecipe = (payload: CreateRecipePayload): Promise<RecipeResponse> =>
  apiRequest('/recipes', { method: 'POST', body: payload })

export const updateRecipe = (id: string, payload: UpdateRecipePayload): Promise<RecipeResponse> =>
  apiRequest(`/recipes/${id}`, { method: 'PATCH', body: payload })

export interface ListIngredientStocksParams extends ListParams {
  location_id?: string
}

/** Solo lectura — sin acción de ajuste directo de `stock_actual`, ese
 * endpoint no existe a propósito (10_MODULE_04_SPEC.md §D). */
export const listIngredientStocks = (
  ingredientId: string,
  params?: ListIngredientStocksParams,
): Promise<Page<IngredientStockResponse>> => apiRequest(withQuery(`/ingredients/${ingredientId}/stocks`, params))

export interface ListInventoryMovementsParams extends ListParams {
  ingredient_id?: string
  location_id?: string
  tipo?: string
  /** YYYY-MM-DD */
  fecha_desde?: string
  /** YYYY-MM-DD */
  fecha_hasta?: string
}

/** Solo lectura — sin endpoint de escritura manual de movimientos
 * (categoría B del backend, fuera de alcance). */
export const listInventoryMovements = (
  params?: ListInventoryMovementsParams,
): Promise<Page<InventoryMovementResponse>> => apiRequest(withQuery('/inventory-movements', params))

// --------------------------------------------------------------------------
// Órdenes (Módulo 02 — 06_MODULE_02_SPEC.md §H, contratos verificados)
// --------------------------------------------------------------------------

export interface CreateOrderItemPayload {
  client_request_id: string
  product_id: string
  cantidad: string
  product_variant_id?: string | null
  comentario?: string | null
  modifier_ids?: string[]
}

export interface CreateOrderPayload {
  client_request_id: string
  location_id: string
  tipo: 'mesa' | 'mostrador'
  /** Obligatorio en la práctica si tipo="mesa" (422 si falta); el backend
   * rechaza si tipo="mostrador" y se envía igual — no mandarlo en ese caso. */
  table_id?: string
  items?: CreateOrderItemPayload[]
}

/** Devuelve OrderDetailResponse (con items[]) — igual que GET /orders/{id}
 * y POST /orders/{id}/cancel, a diferencia del listado (ver ListOrdersParams). */
export const createOrder = (payload: CreateOrderPayload): Promise<OrderDetailResponse> =>
  apiRequest('/orders', { method: 'POST', body: payload })

export interface ListOrdersParams extends ListParams {
  /** Restringido a OrderServiceState en el propio tipo — el backend no
   * valida este filtro, así que nunca se arma con un string arbitrario. */
  estado?: OrderServiceState
  location_id?: string
  table_id?: string
  /** YYYY-MM-DD */
  fecha?: string
}

/** Listado liviano — Page<OrderResponse> SIN items[] anidados (confirmado). */
export const listOrders = (params?: ListOrdersParams): Promise<Page<OrderResponse>> =>
  apiRequest(withQuery('/orders', params))

export const getOrder = (id: string): Promise<OrderDetailResponse> => apiRequest(`/orders/${id}`)

/** POST /orders/{id}/items — devuelve solo el ítem creado, no la orden completa (§H). */
export const addOrderItem = (orderId: string, payload: CreateOrderItemPayload): Promise<OrderItemResponse> =>
  apiRequest(`/orders/${orderId}/items`, { method: 'POST', body: payload })

/** Sin body (§H). */
export const sendItemToKitchen = (orderId: string, itemId: string): Promise<OrderItemResponse> =>
  apiRequest(`/orders/${orderId}/items/${itemId}/send-to-kitchen`, { method: 'POST' })

/** `inventory_disposition` (10_MODULE_04_SPEC.md v1.6 §E.3, verificado
 * contra el OpenAPI real, Bloque 3 del frontend): obligatorio solo si el
 * ítem que se cancela ya tiene `recipe_id` (ya consumió inventario real) —
 * "merma" no vuelve al stock, "devolucion_venta" sí (vía `AJUSTE_POSITIVO`
 * en el backend). Ausente/`null` si el ítem nunca consumió nada. */
export interface CancelOrderItemPayload {
  cancellation_reason_id: string
  cancelacion_detalle?: string | null
  inventory_disposition?: 'merma' | 'devolucion_venta' | null
}

/** Permiso resuelto dinámicamente server-side según el estado real del
 * ítem: `order_items.manage` en nuevo/recibido, `order_items.cancel_in_progress`
 * en en_preparacion/listo (Bloque 3). */
export const cancelOrderItem = (
  orderId: string,
  itemId: string,
  payload: CancelOrderItemPayload,
): Promise<OrderItemResponse> =>
  apiRequest(`/orders/${orderId}/items/${itemId}/cancel`, { method: 'POST', body: payload })

/** `recibido -> en_preparacion -> listo` (Vista de Cocina, §E.3). Un salto
 * (ej. recibido -> listo directo) es rechazado por el backend. */
export const updateKitchenStatus = (
  orderId: string,
  itemId: string,
  estado: 'en_preparacion' | 'listo',
): Promise<OrderItemResponse> =>
  apiRequest(`/orders/${orderId}/items/${itemId}/kitchen-status`, { method: 'PATCH', body: { estado } })

/** `listo -> entregado`, sin body (§H) — acción del garzón en el panel de
 * orden, nunca de la Vista de Cocina (decisión F, §E.3). */
export const deliverItem = (orderId: string, itemId: string): Promise<OrderItemResponse> =>
  apiRequest(`/orders/${orderId}/items/${itemId}/deliver`, { method: 'POST' })

export interface CancelOrderPayload {
  cancellation_reason_id: string
  cancelacion_detalle?: string | null
}

/** Anulación completa de orden (`orders.cancel`, exclusivo GERENTE/ADMIN) —
 * cascada de cancelación de ítems pendientes y liberación de la mesa ya
 * las hace el backend, no el frontend (§H). */
export const cancelOrder = (orderId: string, payload: CancelOrderPayload): Promise<OrderDetailResponse> =>
  apiRequest(`/orders/${orderId}/cancel`, { method: 'POST', body: payload })

// --------------------------------------------------------------------------
// Cobro (08_MODULE_03_CAJA_SPEC.md §H, §F.4b — 09_FRONTEND_MODULE_03_SPEC.md
// §7.3/§7.4, Bloque 2). Contratos confirmados contra el OpenAPI real antes
// de wirear: `monto`/`vuelto` siempre calculados server-side, nunca
// enviados por el cliente; `propina` independiente del cuadre.
// --------------------------------------------------------------------------

export interface RegisterPaymentPayload {
  cash_session_id: string
  payment_method_id: string
  monto_recibido: string
  propina: string
}

export const registerPayment = (
  orderId: string,
  payload: RegisterPaymentPayload,
): Promise<PaymentResponse> => apiRequest(`/orders/${orderId}/payments`, { method: 'POST', body: payload })

export interface VoidPaymentPayload {
  cancellation_reason_id: string
  cancelacion_detalle?: string | null
}

/** Permiso resuelto dinámicamente server-side según el estado real de la
 * orden: `payments.void` si `servida`, `payments.void_after_close`
 * (exclusivo ADMIN) si `cerrada` — mismo criterio que `cancelOrderItem`. */
export const voidPayment = (
  orderId: string,
  paymentId: string,
  payload: VoidPaymentPayload,
): Promise<PaymentResponse> =>
  apiRequest(`/orders/${orderId}/payments/${paymentId}/void`, { method: 'POST', body: payload })

/** Sin body (§H). Cuadre exacto obligatorio — 422 con el detail real
 * ("Faltan $X…"/"Hay un excedente de $X…") si `SUM(payments.monto) !=
 * orders.total`, nunca calculado/anticipado en el cliente. */
export const closeOrder = (orderId: string): Promise<OrderDetailResponse> =>
  apiRequest(`/orders/${orderId}/close`, { method: 'POST' })

// --------------------------------------------------------------------------
// Proveedores (12_MODULE_05_SPEC.md v1.2 §D, §H — Módulo 05 frontend
// Bloque 1). Company-scoped, CRUD estándar — mismo patrón que
// listIngredients/createIngredient/etc.
// --------------------------------------------------------------------------

export const listSuppliers = (params?: ListParams): Promise<Page<SupplierResponse>> =>
  apiRequest(withQuery('/suppliers', params))

export interface CreateSupplierPayload {
  nombre: string
  rut: string
  condiciones_pago?: string | null
}

export interface UpdateSupplierPayload {
  nombre?: string
  rut?: string
  condiciones_pago?: string | null
}

export const createSupplier = (payload: CreateSupplierPayload): Promise<SupplierResponse> =>
  apiRequest('/suppliers', { method: 'POST', body: payload })

export const updateSupplier = (
  id: string,
  payload: UpdateSupplierPayload,
): Promise<SupplierResponse> => apiRequest(`/suppliers/${id}`, { method: 'PATCH', body: payload })

export const deactivateSupplier = (id: string): Promise<SupplierResponse> =>
  apiRequest(`/suppliers/${id}/deactivate`, { method: 'POST' })

export const activateSupplier = (id: string): Promise<SupplierResponse> =>
  apiRequest(`/suppliers/${id}/activate`, { method: 'POST' })

// --------------------------------------------------------------------------
// Órdenes de compra (12_MODULE_05_SPEC.md v1.2 §D, §E, §H — Módulo 05
// frontend Bloque 2). Location-scoped, mismo patrón de detalle con ítems
// anidados que orders/recipes. `PATCH` solo funciona en `borrador`
// (el backend rechaza 409 fuera de ese estado, verificado contra el
// OpenAPI real — bloquea TODO el body, no solo `items`).
// --------------------------------------------------------------------------

export interface ListPurchaseOrdersParams extends ListParams {
  location_id?: string
  estado?: string
}

export const listPurchaseOrders = (
  params?: ListPurchaseOrdersParams,
): Promise<Page<PurchaseOrderResponse>> => apiRequest(withQuery('/purchase-orders', params))

export const getPurchaseOrder = (id: string): Promise<PurchaseOrderDetailResponse> =>
  apiRequest(`/purchase-orders/${id}`)

export interface PurchaseItemInputPayload {
  ingredient_id: string
  cantidad_pedida: string
  costo_unitario_estimado: string
}

export interface CreatePurchaseOrderPayload {
  location_id: string
  supplier_id: string
  fecha: string
  items?: PurchaseItemInputPayload[]
}

export const createPurchaseOrder = (
  payload: CreatePurchaseOrderPayload,
): Promise<PurchaseOrderDetailResponse> =>
  apiRequest('/purchase-orders', { method: 'POST', body: payload })

export interface UpdatePurchaseOrderPayload {
  supplier_id?: string
  fecha?: string
  /** Reemplazo COMPLETO del set de `purchase_items` si viene (incluso
   * `[]` para vaciar la orden) — omitido = no tocar los ítems actuales. */
  items?: PurchaseItemInputPayload[]
}

export const updatePurchaseOrder = (
  id: string,
  payload: UpdatePurchaseOrderPayload,
): Promise<PurchaseOrderDetailResponse> =>
  apiRequest(`/purchase-orders/${id}`, { method: 'PATCH', body: payload })

/** `borrador -> enviada`. */
export const sendPurchaseOrder = (id: string): Promise<PurchaseOrderDetailResponse> =>
  apiRequest(`/purchase-orders/${id}/send`, { method: 'POST' })

/** Solo desde `borrador`/`enviada` (§E, ya cerrado). */
export const cancelPurchaseOrder = (id: string): Promise<PurchaseOrderDetailResponse> =>
  apiRequest(`/purchase-orders/${id}/cancel`, { method: 'POST' })

// --------------------------------------------------------------------------
// Recepciones (12_MODULE_05_SPEC.md v1.2 §D, §H — Módulo 05 frontend
// Bloque 3). `location_id`/`supplier_id` son SIEMPRE obligatorios en el
// body de `POST /purchases`, incluso con `purchase_order_id` presente — el
// backend solo valida que coincidan con los de la orden vinculada, nunca
// los hereda solo (verificado contra el OpenAPI real, §M punto 3).
// --------------------------------------------------------------------------

export interface ListPurchasesParams extends ListParams {
  location_id?: string
  supplier_id?: string
  purchase_order_id?: string
}

export const listPurchases = (params?: ListPurchasesParams): Promise<Page<PurchaseResponse>> =>
  apiRequest(withQuery('/purchases', params))

/** `GET /purchases` (listado) NO trae `items[]` — verificado contra el
 * OpenAPI real (§M punto 1 del frontend spec): hay que pedir el detalle de
 * CADA `purchase` vinculada a una orden para sumar `cantidad_recibida` por
 * ingrediente, no alcanza con el listado. */
export const getPurchase = (id: string): Promise<PurchaseDetailResponse> =>
  apiRequest(`/purchases/${id}`)

export interface PurchaseReceiptItemInputPayload {
  ingredient_id: string
  cantidad_recibida: string
  costo_unitario_real: string
}

export interface CreatePurchasePayload {
  location_id: string
  supplier_id: string
  fecha: string
  purchase_order_id?: string | null
  numero_documento?: string | null
  items: PurchaseReceiptItemInputPayload[]
}

export const createPurchase = (payload: CreatePurchasePayload): Promise<PurchaseDetailResponse> =>
  apiRequest('/purchases', { method: 'POST', body: payload })

export interface ReturnReceiptItemPayload {
  cantidad_devuelta: string
  /** Texto libre, NO el catálogo de `cancellation_reasons` (§F.4 del
   * backend, ya cerrado) — obligatorio. */
  motivo: string
}

/** Devolución a proveedor (`purchases.return`, acción sensible, siempre
 * auditada — §I del backend). Rechaza 422 si `cantidad_devuelta` excede
 * `cantidad_recibida - cantidad_devuelta` ya acumulada. */
export const returnReceiptItem = (
  purchaseId: string,
  receiptItemId: string,
  payload: ReturnReceiptItemPayload,
): Promise<PurchaseReceiptItemResponse> =>
  apiRequest(`/purchases/${purchaseId}/receipt-items/${receiptItemId}/return`, {
    method: 'POST',
    body: payload,
  })
