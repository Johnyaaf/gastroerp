import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import type { CancellationReasonResponse } from '@/api/types'
import { CancellationModal, type CancellationPayload } from './CancellationModal'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

const MOTIVOS: CancellationReasonResponse[] = [
  { id: 'r-1', codigo: 'cliente_se_retiro', nombre: 'Cliente se retiró' },
  { id: 'r-2', codigo: 'otro', nombre: 'Otro' },
]

function mockBackend() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input: RequestInfo | URL) => {
    const url = new URL(String(input))
    if (url.pathname === '/api/v1/cancellation-reasons') {
      return jsonResponse(MOTIVOS)
    }
    throw new Error(`Ruta no mockeada: ${url.pathname}`)
  })
}

describe('CancellationModal', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('sin requiresInventoryDisposition: va directo al motivo, sin paso de disposición, y confirma con inventoryDisposition null', async () => {
    mockBackend()
    const onConfirm = vi.fn<(payload: CancellationPayload) => void>()
    const user = userEvent.setup()

    render(
      <CancellationModal
        open
        title="Cancelar ítem"
        confirmLabel="Confirmar cancelación"
        onClose={() => {}}
        onConfirm={onConfirm}
        submitting={false}
      />,
    )

    // Sin el paso de disposición: el motivo ya está visible de entrada.
    await waitFor(() => expect(screen.getByLabelText('Motivo')).toBeInTheDocument())
    expect(screen.queryByText('Merma')).not.toBeInTheDocument()
    expect(screen.queryByText('Devolución')).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Motivo'), 'r-1')
    await user.click(screen.getByRole('button', { name: 'Confirmar cancelación' }))

    expect(onConfirm).toHaveBeenCalledWith({
      cancellationReasonId: 'r-1',
      detalle: null,
      inventoryDisposition: null,
    })
  })

  it('con requiresInventoryDisposition: pide elegir Merma/Devolución ANTES de mostrar el motivo', async () => {
    mockBackend()
    const onConfirm = vi.fn<(payload: CancellationPayload) => void>()
    const user = userEvent.setup()

    render(
      <CancellationModal
        open
        title="Cancelar ítem"
        confirmLabel="Confirmar cancelación"
        onClose={() => {}}
        onConfirm={onConfirm}
        submitting={false}
        requiresInventoryDisposition
      />,
    )

    // El paso de disposición aparece primero — el motivo todavía no.
    expect(screen.getByText('Merma')).toBeInTheDocument()
    expect(screen.getByText('Devolución')).toBeInTheDocument()
    expect(screen.queryByLabelText('Motivo')).not.toBeInTheDocument()

    // "Siguiente" queda deshabilitado hasta elegir una opción.
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled()

    await user.click(screen.getByText('Merma'))
    expect(screen.getByRole('button', { name: 'Siguiente' })).not.toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Siguiente' }))

    await waitFor(() => expect(screen.getByLabelText('Motivo')).toBeInTheDocument())
    await user.selectOptions(screen.getByLabelText('Motivo'), 'r-2')
    await user.click(screen.getByRole('button', { name: 'Confirmar cancelación' }))

    expect(onConfirm).toHaveBeenCalledWith({
      cancellationReasonId: 'r-2',
      detalle: null,
      inventoryDisposition: 'merma',
    })
  })

  it('"Atrás" desde el motivo vuelve al paso de disposición sin perder la selección', async () => {
    mockBackend()
    const user = userEvent.setup()

    render(
      <CancellationModal
        open
        title="Cancelar ítem"
        confirmLabel="Confirmar cancelación"
        onClose={() => {}}
        onConfirm={() => {}}
        submitting={false}
        requiresInventoryDisposition
      />,
    )

    await user.click(screen.getByText('Devolución'))
    await user.click(screen.getByRole('button', { name: 'Siguiente' }))
    await waitFor(() => expect(screen.getByLabelText('Motivo')).toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Atrás' }))

    expect(screen.getByText('Merma')).toBeInTheDocument()
    const devolucionRadio = screen.getByRole('radio', { name: /Devolución/ })
    expect(devolucionRadio).toBeChecked()
  })

  it('"Cancelar" desde el paso de disposición cierra el modal sin pedir motivo', async () => {
    mockBackend()
    const onClose = vi.fn()
    const user = userEvent.setup()

    render(
      <CancellationModal
        open
        title="Cancelar ítem"
        confirmLabel="Confirmar cancelación"
        onClose={onClose}
        onConfirm={() => {}}
        submitting={false}
        requiresInventoryDisposition
      />,
    )

    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onClose).toHaveBeenCalled()
  })
})
