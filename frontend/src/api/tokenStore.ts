/**
 * Fuente de verdad del access token en memoria — NUNCA en localStorage ni
 * sessionStorage (ver README.md del frontend, sección "Sesión y seguridad").
 * Módulo deliberadamente sin dependencias de React para que api/client.ts
 * pueda leerlo de forma síncrona en cada request sin acoplarse al árbol de
 * componentes.
 */

type Listener = () => void;

let accessToken: string | null = null;
const listeners = new Set<Listener>();

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
  for (const listener of listeners) listener();
}

export function subscribeAccessToken(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
