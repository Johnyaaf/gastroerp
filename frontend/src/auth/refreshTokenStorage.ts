/**
 * El refresh token SÍ se persiste (a diferencia del access token) porque ya
 * es opaco, rotable y revocable server-side (ver backend
 * infrastructure/security/tokens.py) — perderlo solo obliga a un nuevo
 * login, y tenerlo en localStorage es lo que permite que "refrescar la
 * página mantenga la sesión" sin dejar el access token expuesto en
 * almacenamiento persistente.
 */

const STORAGE_KEY = 'gastroerp.refresh_token'

export function getStoredRefreshToken(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredRefreshToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(STORAGE_KEY, token)
    } else {
      localStorage.removeItem(STORAGE_KEY)
    }
  } catch {
    // localStorage puede no estar disponible (modo privado, etc.) — la
    // sesión simplemente no sobrevive a un refresh de página en ese caso.
  }
}
