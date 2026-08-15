import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { DataTable, type Column } from './DataTable'

interface Row {
  id: string
  nombre: string
}

const columns: Column<Row>[] = [{ key: 'nombre', header: 'Nombre', render: (row) => row.nombre }]

const rows: Row[] = [
  { id: '1', nombre: 'Categoría A' },
  { id: '2', nombre: 'Categoría B' },
]

describe('DataTable', () => {
  it('muestra el mensaje de vacío cuando no hay filas', () => {
    render(<DataTable columns={columns} rows={[]} getRowKey={(row) => row.id} emptyMessage="Sin categorías" />)
    expect(screen.getByText('Sin categorías')).toBeInTheDocument()
  })

  it('renderiza las filas tanto en la tabla (desktop) como en la lista de tarjetas (móvil)', () => {
    render(<DataTable columns={columns} rows={rows} getRowKey={(row) => row.id} />)

    // Cada nombre aparece dos veces: una en <table> (desktop) y otra en la
    // lista de tarjetas (móvil) — ambas representaciones coexisten en el DOM,
    // alternadas solo por clases responsive de Tailwind.
    expect(screen.getAllByText('Categoría A')).toHaveLength(2)
    expect(screen.getAllByText('Categoría B')).toHaveLength(2)
  })

  it('la tabla desktop está oculta por defecto y visible desde md (hidden md:block)', () => {
    const { container } = render(<DataTable columns={columns} rows={rows} getRowKey={(row) => row.id} />)
    const tableWrapper = container.querySelector('table')?.parentElement
    expect(tableWrapper?.className).toContain('hidden')
    expect(tableWrapper?.className).toContain('md:block')
  })

  it('la lista de tarjetas está visible por defecto y oculta desde md (md:hidden)', () => {
    const { container } = render(<DataTable columns={columns} rows={rows} getRowKey={(row) => row.id} />)
    const cardList = container.querySelector('ul')
    expect(cardList?.className).toContain('md:hidden')
  })

  it('no muestra pie de paginación si no se provee', () => {
    render(<DataTable columns={columns} rows={rows} getRowKey={(row) => row.id} />)
    expect(screen.queryByText(/Página/)).not.toBeInTheDocument()
  })

  it('muestra el rango y el total, y deshabilita "anterior" en la primera página', () => {
    const onPageChange = vi.fn()
    render(
      <DataTable
        columns={columns}
        rows={rows}
        getRowKey={(row) => row.id}
        pagination={{ page: 1, pageSize: 2, totalItems: 5, onPageChange }}
      />,
    )

    expect(screen.getByText(/Mostrando/)).toHaveTextContent('Mostrando 1–2 de 5')
    expect(screen.getByText('Página 1 de 3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Página anterior' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Página siguiente' })).not.toBeDisabled()
  })

  it('pedir la página siguiente llama a onPageChange con el número correcto', async () => {
    const onPageChange = vi.fn()
    const user = userEvent.setup()
    render(
      <DataTable
        columns={columns}
        rows={rows}
        getRowKey={(row) => row.id}
        pagination={{ page: 1, pageSize: 2, totalItems: 5, onPageChange }}
      />,
    )

    await user.click(screen.getByRole('button', { name: 'Página siguiente' }))
    expect(onPageChange).toHaveBeenCalledWith(2)
  })

  it('deshabilita "siguiente" en la última página', () => {
    render(
      <DataTable
        columns={columns}
        rows={rows}
        getRowKey={(row) => row.id}
        pagination={{ page: 3, pageSize: 2, totalItems: 5, onPageChange: vi.fn() }}
      />,
    )

    expect(screen.getByRole('button', { name: 'Página siguiente' })).toBeDisabled()
    expect(screen.getByText(/Mostrando/)).toHaveTextContent('Mostrando 5–5 de 5')
  })
})
