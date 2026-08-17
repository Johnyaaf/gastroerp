/**
 * Punto único de generación de `client_request_id` — la idempotencia de
 * `POST /orders` y `POST /orders/{id}/items` depende de que el cliente
 * genere el UUID (06_MODULE_02_SPEC.md §F.2, ya establecido en backend).
 * Un solo wrapper facilita mockear en tests que necesiten un id
 * determinístico.
 */
export function generateClientRequestId(): string {
  return crypto.randomUUID()
}
