/**
 * Test de concurrencia REAL, sin mocks del cliente HTTP
 * (07_FRONTEND_MODULE_02_SPEC.md §N: "hooks de polling y de mutación con
 * cliente API real contra backend de test... coherente con la convención ya
 * corregida en 02_ARCHITECTURE.md §4"). Un mock de `fetch` no puede
 * ejercitar una condición de carrera real de Postgres — dos requests
 * concurrentes de verdad contra un backend real, mismo principio que
 * `backend/tests/api/test_orders_concurrency.py::
 * test_apertura_simultanea_de_la_misma_mesa_un_exito_un_conflicto`.
 *
 * Requiere, ANTES de correr este archivo:
 * 1. Un backend real corriendo contra `gastroerp_test`
 *    (`DATABASE_URL=postgresql+asyncpg://.../gastroerp_test .venv/Scripts/
 *    python.exe -m uvicorn gastroerp.main:gastroerp --port 8199`, o el
 *    puerto que se pase en VITE_API_BASE_URL).
 * 2. Datos reales sembrados con
 *    `python backend/scripts/pos_e2e_fixture.py setup` — su salida JSON
 *    (a stdout) va en la variable de entorno `VITE_POS_E2E_FIXTURE`
 *    (prefijo `VITE_` a propósito: es la única forma de que Vite exponga
 *    una env var en `import.meta.env` sin agregar `@types/node` solo para
 *    este archivo — este proyecto no lo usa en ningún otro lado).
 * 3. `VITE_API_BASE_URL=http://127.0.0.1:8199/api/v1` apuntando a ese backend.
 *
 * Sin `VITE_POS_E2E_FIXTURE` definida, el describe entero se saltea
 * explícitamente (`describe.skip`) — no rompe `npm test` en un checkout
 * limpio sin este setup manual. Ver el informe de entrega para el comando
 * completo copiable.
 */
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { ApiError } from '@/api/client'
import { setAccessToken } from '@/api/tokenStore'
import { createOrder } from '@/api/resources'

interface PosE2eFixture {
  company_id: string
  location_id: string
  table_id: string
  email: string
  password: string
}

const fixtureRaw = (import.meta.env.VITE_POS_E2E_FIXTURE as string | undefined) ?? ''
const apiBaseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'

const describeReal = fixtureRaw ? describe : describe.skip

describeReal('Apertura de mesa — concurrencia real contra backend real (sin mocks)', () => {
  let fixture: PosE2eFixture

  beforeAll(async () => {
    fixture = JSON.parse(fixtureRaw as string) as PosE2eFixture

    const response = await fetch(`${apiBaseUrl}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: fixture.email, password: fixture.password }),
    })
    if (!response.ok) {
      throw new Error(
        `No se pudo autenticar contra ${apiBaseUrl} para el test de concurrencia real (${response.status}). ` +
          '¿Está el backend E2E corriendo contra gastroerp_test?',
      )
    }
    const tokens = (await response.json()) as { access_token: string }
    setAccessToken(tokens.access_token)
  })

  afterAll(() => {
    setAccessToken(null)
  })

  it('dos requests simultáneos abriendo la misma mesa: exactamente uno tiene éxito, el otro recibe 409 real', async () => {
    const attempt = async (): Promise<'ok' | 'conflict'> => {
      try {
        await createOrder({
          client_request_id: crypto.randomUUID(),
          location_id: fixture.location_id,
          tipo: 'mesa',
          table_id: fixture.table_id,
        })
        return 'ok'
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) return 'conflict'
        throw err
      }
    }

    const results = await Promise.all([attempt(), attempt()])

    expect(results.filter((r) => r === 'ok')).toHaveLength(1)
    expect(results.filter((r) => r === 'conflict')).toHaveLength(1)
  })
})
