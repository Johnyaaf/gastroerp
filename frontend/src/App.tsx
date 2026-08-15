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
          </Route>

          <Route path="/404" element={<NotFoundPage />} />
          <Route path="*" element={<Navigate to="/404" replace />} />
        </Routes>
      </AuthProvider>
    </ToastProvider>
  )
}
