import { useState } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Drawer } from './Drawer'

function TestHarness() {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button onClick={() => setOpen(true)}>abrir-drawer</button>
      <Drawer
        open={open}
        onClose={() => setOpen(false)}
        title="Nueva categoría"
        footer={<button>Guardar</button>}
      >
        <button>Acción dentro</button>
      </Drawer>
    </div>
  )
}

describe('Drawer — focus-trap', () => {
  it('mueve el foco dentro del panel al abrirse', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)

    await user.click(screen.getByText('abrir-drawer'))

    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' }))
    })
  })

  it('Tab desde el último elemento vuelve al primero (atrapado, no se escapa del panel)', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-drawer'))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    // Cerrar -> Acción dentro -> Guardar (último foco dentro del panel)
    await user.tab()
    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Guardar' }))

    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' }))
  })

  it('Shift+Tab desde el primer elemento va al último (atrapado en la otra dirección)', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-drawer'))
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    await user.tab({ shift: true })
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Guardar' }))
  })

  it('el botón "abrir-drawer" externo nunca recibe foco por Tab mientras el drawer está abierto', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    const trigger = screen.getByText('abrir-drawer')
    await user.click(trigger)
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Cerrar' })))

    await user.tab()
    await user.tab()
    await user.tab()
    await user.tab()
    await user.tab()

    expect(document.activeElement).not.toBe(trigger)
  })

  it('Escape cierra el drawer', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    await user.click(screen.getByText('abrir-drawer'))
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())

    await user.keyboard('{Escape}')

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('al cerrar, devuelve el foco al elemento que lo tenía antes de abrir', async () => {
    const user = userEvent.setup()
    render(<TestHarness />)
    const trigger = screen.getByText('abrir-drawer')
    trigger.focus()

    await user.click(trigger)
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())

    await user.keyboard('{Escape}')

    await waitFor(() => expect(document.activeElement).toBe(trigger))
  })

  it('no renderiza nada cuando open es false', () => {
    render(
      <Drawer open={false} onClose={vi.fn()} title="Oculto">
        <p>contenido</p>
      </Drawer>,
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('sin título (caso menú de navegación mobile), igual atrapa el foco dentro del panel', async () => {
    function NoTitleHarness() {
      const [open, setOpen] = useState(false)
      return (
        <div>
          <button onClick={() => setOpen(true)}>abrir-nav</button>
          <Drawer open={open} onClose={() => setOpen(false)}>
            <button>Primer link</button>
            <button>Segundo link</button>
          </Drawer>
        </div>
      )
    }
    const user = userEvent.setup()
    render(<NoTitleHarness />)

    await user.click(screen.getByText('abrir-nav'))

    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Primer link' }))
    })

    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Segundo link' }))

    await user.tab()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Primer link' }))
  })

  it('escribir un espacio en un campo del drawer no lo cierra (regresión: onClose inline no memoizada)', async () => {
    // Reproduce el caso real de cualquier pantalla que pase `onClose={() =>
    // ...}` inline (la inmensa mayoría) y tenga un input de texto dentro: si
    // el efecto de focus-trap dependiera de `onClose` por referencia, se
    // re-ejecutaría en cada tecla, devolviendo el foco al botón "Cerrar" —
    // y un espacio sobre un <button> enfocado dispara un click nativo que
    // cerraría el drawer solo a mitad de tipeo.
    function TestHarnessWithInput() {
      const [open, setOpen] = useState(true)
      const [value, setValue] = useState('')
      return (
        <div>
          <Drawer open={open} onClose={() => setOpen(false)} title="Nuevo local">
            <input aria-label="Nombre" value={value} onChange={(event) => setValue(event.target.value)} />
          </Drawer>
        </div>
      )
    }
    const user = userEvent.setup()
    render(<TestHarnessWithInput />)

    await user.type(screen.getByLabelText('Nombre'), 'Sucursal Sur')

    expect(screen.getByRole('dialog', { name: 'Nuevo local' })).toBeInTheDocument()
    expect(screen.getByLabelText('Nombre')).toHaveValue('Sucursal Sur')
  })
})
