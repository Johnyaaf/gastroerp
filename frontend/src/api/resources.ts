/**
 * Lecturas mínimas usadas por el Dashboard de configuración (Incremento 1 de
 * frontend). Cada función mapea 1:1 a un endpoint real que ya existe en el
 * backend — no se inventa ninguno. Si el usuario no tiene el permiso
 * correspondiente, el backend responde 403 y el caller decide cómo tratarlo
 * (el Dashboard las trata como "sección no disponible para tu rol").
 */
import { apiRequest } from './client'
import type {
  CategoryResponse,
  CompanyResponse,
  KitchenStationResponse,
  LocationResponse,
  PaymentMethodResponse,
  ProductResponse,
  UserResponse,
} from './types'

export const getCompany = (): Promise<CompanyResponse> => apiRequest('/company')

export const listLocations = (): Promise<LocationResponse[]> => apiRequest('/locations')

export const listUsers = (): Promise<UserResponse[]> => apiRequest('/users')

export const listCategories = (): Promise<CategoryResponse[]> => apiRequest('/categories')

export const listProducts = (): Promise<ProductResponse[]> => apiRequest('/products')

export const listKitchenStations = (): Promise<KitchenStationResponse[]> =>
  apiRequest('/kitchen-stations')

export const listPaymentMethods = (): Promise<PaymentMethodResponse[]> =>
  apiRequest('/payment-methods')
