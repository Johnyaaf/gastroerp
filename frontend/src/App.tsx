import { Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '@/auth/AuthContext'
import { ProtectedRoute, PermissionRoute } from '@/auth/ProtectedRoute'
import { LocationProvider } from '@/location/LocationContext'
import { AppShell } from '@/components/layout/AppShell'
import { ToastProvider } from '@/components/ui/Toast'
import { LoginPage } from '@/pages/LoginPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { EmpresaPage } from '@/pages/EmpresaPage'
import { LocalesPage } from '@/pages/LocalesPage'
import { UsuariosPage } from '@/pages/UsuariosPage'
import { UsuarioFormPage } from '@/pages/UsuarioFormPage'
import { RolesPage } from '@/pages/RolesPage'
import { CategoriasPage } from '@/pages/CategoriasPage'
import { EstacionesPage } from '@/pages/EstacionesPage'
import { MediosDePagoPage } from '@/pages/MediosDePagoPage'
import { TerminalesPage } from '@/pages/TerminalesPage'
import { CajasPage } from '@/pages/CajasPage'
import { HistorialTurnosPage } from '@/pages/HistorialTurnosPage'
import { MotivosCancelacionPage } from '@/pages/MotivosCancelacionPage'
import { MesasPage } from '@/pages/MesasPage'
import { ProductosPage } from '@/pages/ProductosPage'
import { ProductoFormPage } from '@/pages/ProductoFormPage'
import { ModificadoresPage } from '@/pages/ModificadoresPage'
import { UnidadesDeMedidaPage } from '@/pages/UnidadesDeMedidaPage'
import { IngredientesPage } from '@/pages/IngredientesPage'
import { RecetasPage } from '@/pages/RecetasPage'
import { MovimientosInventarioPage } from '@/pages/MovimientosInventarioPage'
import { ProveedoresPage } from '@/pages/ProveedoresPage'
import { OrdenesCompraPage } from '@/pages/OrdenesCompraPage'
import { OrdenCompraFormPage } from '@/pages/OrdenCompraFormPage'
import { RecepcionesPage } from '@/pages/RecepcionesPage'
import { RecepcionFormPage } from '@/pages/RecepcionFormPage'
import { RecepcionDetailPage } from '@/pages/RecepcionDetailPage'
import { PosLayout } from '@/pages/pos/PosLayout'
import { MesasPosPage } from '@/pages/pos/MesasPosPage'
import { OrdenPosPage } from '@/pages/pos/OrdenPosPage'
import { CocinaPosPage } from '@/pages/pos/CocinaPosPage'
import { TurnoPosPage } from '@/pages/pos/TurnoPosPage'
import { ForbiddenPage } from '@/pages/ForbiddenPage'
import { NotFoundPage } from '@/pages/NotFoundPage'

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/403" element={<ForbiddenPage />} />

          <Route
            element={
              <ProtectedRoute>
                <LocationProvider>
                  <AppShell />
                </LocationProvider>
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route
              path="empresa"
              element={
                <PermissionRoute permission="company.manage">
                  <EmpresaPage />
                </PermissionRoute>
              }
            />
            <Route
              path="locales"
              element={
                <PermissionRoute permission="locations.view">
                  <LocalesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="usuarios"
              element={
                <PermissionRoute permission="users.view">
                  <UsuariosPage />
                </PermissionRoute>
              }
            />
            <Route
              path="usuarios/nuevo"
              element={
                <PermissionRoute permission="users.create">
                  <UsuarioFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="usuarios/:userId/editar"
              element={
                <PermissionRoute permission="users.edit">
                  <UsuarioFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="roles"
              element={
                <PermissionRoute permission="roles.view">
                  <RolesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="categorias"
              element={
                <PermissionRoute permission="categories.view">
                  <CategoriasPage />
                </PermissionRoute>
              }
            />
            <Route
              path="estaciones"
              element={
                <PermissionRoute permission="kitchen_stations.view">
                  <EstacionesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="medios-de-pago"
              element={
                <PermissionRoute permission="payment_methods.view">
                  <MediosDePagoPage />
                </PermissionRoute>
              }
            />
            <Route
              path="terminales"
              element={
                <PermissionRoute permission="pos_terminals.view">
                  <TerminalesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="cajas"
              element={
                <PermissionRoute permission="cash_registers.view">
                  <CajasPage />
                </PermissionRoute>
              }
            />
            <Route
              path="turnos"
              element={
                <PermissionRoute permission="cash_sessions.view">
                  <HistorialTurnosPage />
                </PermissionRoute>
              }
            />
            <Route
              path="mesas"
              element={
                <PermissionRoute permission="tables.view">
                  <MesasPage />
                </PermissionRoute>
              }
            />
            {/* Sin PermissionRoute: catálogo de sistema, cualquier usuario autenticado lo puede ver (§2.0). */}
            <Route path="motivos-cancelacion" element={<MotivosCancelacionPage />} />
            <Route
              path="productos"
              element={
                <PermissionRoute permission="products.view">
                  <ProductosPage />
                </PermissionRoute>
              }
            />
            <Route
              path="productos/nuevo"
              element={
                <PermissionRoute permission="products.manage">
                  <ProductoFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="productos/:productId"
              element={
                <PermissionRoute permission="products.view">
                  <ProductoFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="modificadores"
              element={
                <PermissionRoute permission="modifier_groups.view">
                  <ModificadoresPage />
                </PermissionRoute>
              }
            />
            <Route
              path="unidades-de-medida"
              element={
                <PermissionRoute permission="units_of_measure.view">
                  <UnidadesDeMedidaPage />
                </PermissionRoute>
              }
            />
            <Route
              path="ingredientes"
              element={
                <PermissionRoute permission="ingredients.view">
                  <IngredientesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="recetas"
              element={
                <PermissionRoute permission="recipes.view">
                  <RecetasPage />
                </PermissionRoute>
              }
            />
            <Route
              path="movimientos-inventario"
              element={
                <PermissionRoute permission="inventory.view">
                  <MovimientosInventarioPage />
                </PermissionRoute>
              }
            />
            <Route
              path="proveedores"
              element={
                <PermissionRoute permission="suppliers.view">
                  <ProveedoresPage />
                </PermissionRoute>
              }
            />
            <Route
              path="ordenes-compra"
              element={
                <PermissionRoute permission="purchase_orders.view">
                  <OrdenesCompraPage />
                </PermissionRoute>
              }
            />
            <Route
              path="ordenes-compra/nueva"
              element={
                <PermissionRoute permission="purchase_orders.manage">
                  <OrdenCompraFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="ordenes-compra/:orderId"
              element={
                <PermissionRoute permission="purchase_orders.view">
                  <OrdenCompraFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="recepciones"
              element={
                <PermissionRoute permission="purchases.view">
                  <RecepcionesPage />
                </PermissionRoute>
              }
            />
            <Route
              path="recepciones/nueva"
              element={
                <PermissionRoute permission="purchases.manage">
                  <RecepcionFormPage />
                </PermissionRoute>
              }
            />
            <Route
              path="recepciones/:purchaseId"
              element={
                <PermissionRoute permission="purchases.view">
                  <RecepcionDetailPage />
                </PermissionRoute>
              }
            />
          </Route>

          {/* Modo POS (07_FRONTEND_MODULE_02_SPEC.md §D): rama de rutas
              separada, sin el sidebar administrativo — su propio
              LocationProvider, mismo AuthProvider raíz. */}
          <Route
            path="/pos"
            element={
              <ProtectedRoute>
                <LocationProvider>
                  <PermissionRoute permission={['orders.create', 'orders.view']}>
                    <PosLayout />
                  </PermissionRoute>
                </LocationProvider>
              </ProtectedRoute>
            }
          >
            <Route index element={<MesasPosPage />} />
            <Route path="ordenes/:orderId" element={<OrdenPosPage />} />
            <Route
              path="cocina"
              element={
                <PermissionRoute permission="order_items.update_kitchen_status">
                  <CocinaPosPage />
                </PermissionRoute>
              }
            />
            <Route
              path="turno"
              element={
                <PermissionRoute permission="cash_sessions.view">
                  <TurnoPosPage />
                </PermissionRoute>
              }
            />
          </Route>

          <Route path="/404" element={<NotFoundPage />} />
          <Route path="*" element={<Navigate to="/404" replace />} />
        </Routes>
      </AuthProvider>
    </ToastProvider>
  )
}
