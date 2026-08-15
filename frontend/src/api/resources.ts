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
  UserResponse,
} from './types'

export interface ListParams {
  limit?: number
  offset?: number
}

function withQuery(path: string, params?: ListParams): string {
  if (!params) return path
  const search = new URLSearchParams()
  if (params.limit !== undefined) search.set('limit', String(params.limit))
  if (params.offset !== undefined) search.set('offset', String(params.offset))
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

export const getCompany = (): Promise<CompanyResponse> => apiRequest('/company')

export const listLocations = (params?: ListParams): Promise<Page<LocationResponse>> =>
  apiRequest(withQuery('/locations', params))

export const listUsers = (params?: ListParams): Promise<Page<UserResponse>> =>
  apiRequest(withQuery('/users', params))

export const listCategories = (params?: ListParams): Promise<Page<CategoryResponse>> =>
  apiRequest(withQuery('/categories', params))

export const listProducts = (params?: ListParams): Promise<Page<ProductResponse>> =>
  apiRequest(withQuery('/products', params))

export const listKitchenStations = (params?: ListParams): Promise<Page<KitchenStationResponse>> =>
  apiRequest(withQuery('/kitchen-stations', params))

export const listPaymentMethods = (params?: ListParams): Promise<Page<PaymentMethodResponse>> =>
  apiRequest(withQuery('/payment-methods', params))
