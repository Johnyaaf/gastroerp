import { useState } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Modal } from './Modal'

function TestHarness() {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button onClick={() => setOpen(true)}>abrir-modal</button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Confirmar acción"
        footer={<button>Guardar</button>}
      >
        <button>Acción dentro</button>
      </Modal>
    </div>
  )
}

describe('Modal — focus-trap', () => {
  it('mueve el foco dentro del diálogo al abrirse', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)

    await user.click(screen.getByText('abrir-modal'))

    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' }))
    })
  })

  it('Tab desde el último elemento vuelve al primero (atrapado, no se escapa del diálogo)', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-modal'))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    // Cerrar -> Acción dentro -> Guardar (último foco dentro del diálogo)
    await user.tab()
    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Guardar' }))

    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' }))
  })

  it('Shift+Tab desde el primer elemento va al último (atrapado en la otra dirección)', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-modal'))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    await user.tab({ shift: true })
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Guardar' }))
  })

  it('el botón "abrir-modal" externo nunca recibe foco por Tab mientras el modal está abierto', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    const trigger = screen.getByText('abrir-modal')
    await user.click(trigger)
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    await user.tab()
    await user.tab()
    await user.tab()
    await user.tab()
    await user.tab()

    expect(document.activeElement).not.toBe(trigger)
  })

  it('Escape cierra el modal', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-modal'))
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())

    await user.keyboard('{Escape}')

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('al cerrar, devuelve el foco al elemento que lo tenía antes de abrir', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    const trigger = screen.getByText('abrir-modal')
    trigger.focus()

    await user.click(trigger)
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())

    await user.keyboard('{Escape}')

    await waitFor(() => expect(document.activeElement).toBe(trigger))
  })

  it('no renderiza nada cuando open es false', () => {
    render(
      <Modal open={false} onClose={vi.fn()} title="Oculto">
        <p>contenido</p>
      </Modal>,
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
