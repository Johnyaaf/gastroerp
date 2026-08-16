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
  CategoryResponse,
  CompanyResponse,
  KitchenStationResponse,
  LocationResponse,
  Page,
  PaymentMethodResponse,
  ProductResponse,
  RoleResponse,
  UserResponse,
} from './types'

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

export const listProducts = (params?: ListParams): Promise<Page<ProductResponse>> =>
  apiRequest(withQuery('/products', params))

export const listKitchenStations = (params?: ListParams): Promise<Page<KitchenStationResponse>> =>
  apiRequest(withQuery('/kitchen-stations', params))

export const listPaymentMethods = (params?: ListParams): Promise<Page<PaymentMethodResponse>> =>
  apiRequest(withQuery('/payment-methods', params))
