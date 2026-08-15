import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ConfirmDialog } from './ConfirmDialog'

describe('ConfirmDialog', () => {
  it('no renderiza nada cuando open es false', () => {
    render(
      <ConfirmDialog
        open={false}
        title="Desactivar categoría"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )
    expect(screen.queryByText('Desactivar categoría')).not.toBeInTheDocument()
  })

  it('muestra título y descripción, y llama a onConfirm/onCancel', async () => {
    const onConfirm = vi.fn()
    const onCancel = vi.fn()
    const user = userEvent.setup()

    render(
      <ConfirmDialog
        open
        title="Desactivar categoría"
        description="Esta acción se puede revertir más adelante."
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    )

    expect(screen.getByText('Desactivar categoría')).toBeInTheDocument()
    expect(screen.getByText('Esta acción se puede revertir más adelante.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('respeta las etiquetas personalizadas de los botones', () => {
    render(
      <ConfirmDialog
        open
        title="Cambiar permisos de GERENTE"
        confirmLabel="Sí, aplicar cambios"
        cancelLabel="Volver"
        tone="primary"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )

    expect(screen.getByRole('button', { name: 'Sí, aplicar cambios' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Volver' })).toBeInTheDocument()
  })

  it('deshabilita ambos botones mientras isLoading es true', () => {
    render(
      <ConfirmDialog
        open
        title="Desactivar usuario"
        isLoading
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    )

    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
  })
})
