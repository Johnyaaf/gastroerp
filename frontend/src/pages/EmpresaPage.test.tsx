import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/tokenStore'
import { ToastProvider } from '@/components/ui/Toast'
import type { CompanyResponse } from '@/api/types'
import { EmpresaPage } from './EmpresaPage'

function renderPage() {
  return render(
    <ToastProvider>
      <EmpresaPage />
    </ToastProvider>,
  )
}

const COMPANY: CompanyResponse = {
  id: 'c1',
  razon_social: 'Restaurante Demo SpA',
  rut: '12.345.678-5',
  nombre_comercial: 'Demo',
  plan: 'lite',
  activo: true,
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

describe('EmpresaPage', () => {
  beforeEach(() => {
    setAccessToken('token-de-prueba')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it('carga y muestra los datos actuales de la empresa en el formulario', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(COMPANY))

    renderPage()

    await waitFor(() => expect(screen.getByLabelText('Razón social')).toHaveValue('Restaurante Demo SpA'))
    expect(screen.getByLabelText('RUT')).toHaveValue('12.345.678-5')
    expect(screen.getByLabelText('Nombre comercial')).toHaveValue('Demo')
    expect(screen.getByLabelText('Estado')).toHaveValue('true')
  })

  it('muestra error con reintento si falla la carga inicial', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new Error('network down'))
      .mockResolvedValueOnce(jsonResponse(COMPANY))

    const user = userEvent.setup()
    renderPage()

    await screen.findByText('No se pudo cargar la información de la empresa.')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    await waitFor(() => expect(screen.getByLabelText('Razón social')).toHaveValue('Restaurante Demo SpA'))
    expect(fetchSpy).toHaveBeenCalledTimes(2)
  })

  it('valida el RUT en el frontend antes de llamar al backend', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(COMPANY))
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByLabelText('RUT')).toHaveValue('12.345.678-5'))

    const rutInput = screen.getByLabelText('RUT')
    await user.clear(rutInput)
    await user.type(rutInput, '12.345.678-9')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('RUT inválido')).toBeInTheDocument()
    // Solo el GET inicial — el submit inválido nunca llegó a la red.
    expect(fetchSpy).toHaveBeenCalledTimes(1)
  })

  it('guarda cambios válidos y muestra un toast de éxito, sin ConfirmDialog', async () => {
    const updated: CompanyResponse = { ...COMPANY, razon_social: 'Restaurante Demo SpA (editado)' }
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_input, init?: RequestInit) => {
      if (init?.method === 'PATCH') return jsonResponse(updated)
      return jsonResponse(COMPANY)
    })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByLabelText('Razón social')).toHaveValue('Restaurante Demo SpA'))

    const razonSocialInput = screen.getByLabelText('Razón social')
    await user.clear(razonSocialInput)
    await user.type(razonSocialInput, 'Restaurante Demo SpA (editado)')

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Empresa actualizada correctamente.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('mapea el error 422 "RUT inválido" que devuelve el backend al campo RUT', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_input, init?: RequestInit) => {
      if (init?.method === 'PATCH') return jsonResponse({ detail: 'RUT inválido' }, 422)
      return jsonResponse(COMPANY)
    })
    const user = userEvent.setup()

    renderPage()
    await waitFor(() => expect(screen.getByLabelText('RUT')).toHaveValue('12.345.678-5'))

    // Un RUT que pasa la validación del frontend pero el backend igual rechaza.
    const rutInput = screen.getByLabelText('RUT')
    await user.clear(rutInput)
    await user.type(rutInput, '1.000.005-K')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('RUT inválido')).toBeInTheDocument()
  })
})
