import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { RecepcionesPage } from './RecepcionesPage'

function renderAt(path: string, state?: unknown) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: path, state }]}>
      <Routes>
        <Route path="/recepciones" element={<RecepcionesPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('RecepcionesPage (placeholder de ruta, Bloque 3 todavía no construido)', () => {
  it('sin state: muestra el mensaje genérico, sin lanzar', () => {
    renderAt('/recepciones')
    expect(screen.getByText('Recepciones')).toBeInTheDocument()
    expect(
      screen.getByText(/Registro de recepciones \(con y sin orden de compra previa\)/),
    ).toBeInTheDocument()
  })

  it('con purchaseOrderId en el state de navegación: lo refleja en el texto', () => {
    renderAt('/recepciones', { purchaseOrderId: 'po-1' })
    expect(screen.getByText(/orden de compra seleccionada \(id po-1\)/)).toBeInTheDocument()
  })
})
