# GastroERP — Frontend

React + TypeScript + Vite + Tailwind CSS. Consume el backend de
`../backend` (FastAPI). Incremento 1: base funcional (design system, App
Shell, autenticación real, Dashboard de configuración) — no las 13 pantallas
del Módulo 01 todavía.

## Levantar en desarrollo

```powershell
cd frontend
npm install
copy .env.example .env    # ajustar VITE_API_BASE_URL si el backend no corre en localhost:8000
npm run dev
```

Por defecto sirve en `http://localhost:5173`. El backend debe estar corriendo
y su `CORS_ALLOWED_ORIGINS` (en `backend/.env`) debe incluir ese origen — ya
viene configurado así en el `.env` de desarrollo del backend.

## Scripts

- `npm run dev` — servidor de desarrollo con HMR.
- `npm run build` — type-check (`tsc -b`) + build de producción.
- `npm run test` — suite de tests (Vitest + Testing Library).
- `npm run lint` — oxlint.

## Sesión y seguridad (decisión de arquitectura, no implícita)

- El **access token vive solo en memoria** (`src/api/tokenStore.ts`), nunca en
  `localStorage` ni `sessionStorage` — reduce la superficie de robo vía XSS.
  Se pierde al recargar la página, a propósito.
- El **refresh token sí se persiste** en `localStorage`
  (`src/auth/refreshTokenStorage.ts`) porque el backend ya lo emite opaco,
  rotable y revocable server-side (ver `backend/gastroerp/infrastructure/security/tokens.py`)
  — perderlo solo obliga a un nuevo login.
- Al montar la app (`AuthProvider` en `src/auth/AuthContext.tsx`), si hay un
  refresh token guardado, se canjea por un access token nuevo **antes** de
  mostrar cualquier pantalla protegida (estado `status: "initializing"` con un
  loader de pantalla completa). Así "refrescar la página mantiene la sesión"
  sin haber dejado nunca el access token en almacenamiento persistente.
- En un 401 de cualquier request autenticada, `src/api/client.ts` dispara un
  único intento de refresh (deduplicado — múltiples 401 simultáneos no
  disparan múltiples refresh) y reintenta la request original una vez.
- **Los permisos NUNCA se guardan en el JWT** (decisión cerrada del backend).
  `GET /auth/me` es la única fuente de verdad de permisos/rol/locales
  autorizados; `AuthContext.hasPermission()` lee siempre esa respuesta, nunca
  decodifica el token. `PermissionGuard` y `PermissionRoute` son UX — ocultan
  o bloquean pantallas — la autorización real siempre se vuelve a validar en
  el backend en cada request.

## Estructura

```
src/
  api/          cliente HTTP centralizado, tipos alineados con el backend, endpoints
  auth/         AuthContext, PermissionGuard, ProtectedRoute, storage del refresh token
  location/     LocationContext (local activo seleccionado)
  components/
    ui/         design system (Button, Input, Select, Badge, Card, Table, Modal, Drawer, estados)
    layout/     AppShell, Sidebar, Topbar, Breadcrumbs
  pages/        LoginPage, DashboardPage, ForbiddenPage, NotFoundPage
  hooks/        useApiResource (fetch simple con loading/error, usado por el Dashboard)
  test/         setup de Vitest + fixtures compartidas
```

## Design system

Tokens de color en `src/index.css` vía `@theme` (Tailwind v4). El color
primario (`--color-brand-*`) es un azul neutro **placeholder** — el color
definitivo de marca todavía no está decidido (Product Owner); cambiar esas
variables re-tematiza toda la app sin tocar componentes. Sin modo oscuro por
ahora.
