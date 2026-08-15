import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider, useToast } from './Toast'

function TestConsumer() {
  const toast = useToast()
  return (
    <div>
      <button onClick={() => toast.success('Producto creado')}>disparar-success</button>
      <button onClick={() => toast.error('No se pudo guardar')}>disparar-error</button>
      <button onClick={() => toast.info('Tu sesión expiró, ingresa nuevamente')}>disparar-info</button>
    </div>
  )
}

describe('ToastProvider / useToast', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('muestra un toast de éxito al dispararlo', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <TestConsumer />
      </ToastProvider>,
    )

    await user.click(screen.getByText('disparar-success'))

    expect(screen.getByRole('status')).toHaveTextContent('Producto creado')
  })

  it('apila varios toasts a la vez', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <TestConsumer />
      </ToastProvider>,
    )

    await user.click(screen.getByText('disparar-success'))
    await user.click(screen.getByText('disparar-error'))

    expect(screen.getAllByRole('status')).toHaveLength(2)
  })

  it('se puede cerrar manualmente antes de que expire', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <TestConsumer />
      </ToastProvider>,
    )

    await user.click(screen.getByText('disparar-success'))
    await user.click(screen.getByRole('button', { name: 'Cerrar notificación' }))

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('se auto-descarta pasado el tiempo de espera', async () => {
    vi.useFakeTimers()
    render(
      <ToastProvider>
        <TestConsumer />
      </ToastProvider>,
    )

    fireEvent.click(screen.getByText('disparar-info'))
    expect(screen.getByRole('status')).toBeInTheDocument()

    act(() => {
      vi.advanceTimersByTime(5000)
    })

    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('useToast fuera de un ToastProvider lanza un error explícito', () => {
    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => render(<TestConsumer />)).toThrow('useToast debe usarse dentro de <ToastProvider>')
    consoleErrorSpy.mockRestore()
  })
})
