/**
 * Test de concurrencia REAL, sin mocks del cliente HTTP
 * (07_FRONTEND_MODULE_02_SPEC.md §N, mismo criterio ya aplicado en
 * `MesasPosPage.concurrency.test.tsx`; 09_FRONTEND_MODULE_03_SPEC.md §6,
 * Bloque 1: "409 si otro dispositivo abrió un turno en la misma caja
 * simultáneamente"). Un mock de `fetch` no puede ejercitar una condición de
 * carrera real de Postgres — dos requests concurrentes de verdad contra un
 * backend real, mismo principio que
 * `backend/tests/api/test_cash_sessions_concurrency.py`.
 *
 * Requiere, ANTES de correr este archivo:
 * 1. Un backend real corriendo contra `gastroerp_test`
 *    (`DATABASE_URL=postgresql+asyncpg://.../gastroerp_test .venv/Scripts/
 *    python.exe -m uvicorn gastroerp.main:gastroerp --port 8199`, o el
 *    puerto que se pase en VITE_API_BASE_URL).
 * 2. Datos reales sembrados con
 *    `python backend/scripts/pos_e2e_fixture.py setup` (extendido en este
 *    Bloque con una `cash_register_id`) — su salida JSON (a stdout) va en
 *    la variable de entorno `VITE_POS_E2E_FIXTURE`.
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
import { openCashSession } from '@/api/resources'

interface PosE2eFixture {
  company_id: string
  location_id: string
  table_id: string
  cash_register_id: string
  email: string
  password: string
}

const fixtureRaw = (import.meta.env.VITE_POS_E2E_FIXTURE as string | undefined) ?? ''
const apiBaseUrl =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'

const describeReal = fixtureRaw ? describe : describe.skip

describeReal('Apertura de turno de caja — concurrencia real contra backend real (sin mocks)', () => {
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

  it('dos requests simultáneos abriendo turno en la misma caja: exactamente uno tiene éxito, el otro recibe 409 real', async () => {
    const attempt = async (): Promise<'ok' | 'conflict'> => {
      try {
        await openCashSession({ cash_register_id: fixture.cash_register_id, fondo_inicial: '10000' })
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
