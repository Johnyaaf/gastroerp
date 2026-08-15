import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LocationProvider, useActiveLocation } from './LocationContext'
import { makeMe } from '@/test/fixtures'

const mockUseAuth = vi.hoisted(() => vi.fn())
vi.mock('@/auth/AuthContext', () => ({ useAuth: mockUseAuth }))

function TestConsumer() {
  const { locations, selectedLocationId, selectLocation } = useActiveLocation()
  return (
    <div>
      <p data-testid="selected">{selectedLocationId ?? 'none'}</p>
      {locations.map((loc) => (
        <button key={loc.id} onClick={() => selectLocation(loc.id)}>
          {loc.nombre}
        </button>
      ))}
    </div>
  )
}

describe('LocationContext', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('selecciona el primer local autorizado por defecto', () => {
    mockUseAuth.mockReturnValue({
      me: makeMe({
        locations: [
          { id: 'loc-1', nombre: 'Local 1' },
          { id: 'loc-2', nombre: 'Local 2' },
        ],
      }),
    })

    render(
      <LocationProvider>
        <TestConsumer />
      </LocationProvider>,
    )

    expect(screen.getByTestId('selected')).toHaveTextContent('loc-1')
  })

  it('permite cambiar de local y persiste la selección', async () => {
    mockUseAuth.mockReturnValue({
      me: makeMe({
        locations: [
          { id: 'loc-1', nombre: 'Local 1' },
          { id: 'loc-2', nombre: 'Local 2' },
        ],
      }),
    })
    const user = userEvent.setup()

    render(
      <LocationProvider>
        <TestConsumer />
      </LocationProvider>,
    )

    await user.click(screen.getByText('Local 2'))

    expect(screen.getByTestId('selected')).toHaveTextContent('loc-2')
    expect(localStorage.getItem('gastroerp.selected_location_id')).toBe('loc-2')
  })

  it('ignora un local guardado que ya no está autorizado', () => {
    localStorage.setItem('gastroerp.selected_location_id', 'loc-viejo')
    mockUseAuth.mockReturnValue({
      me: makeMe({ locations: [{ id: 'loc-1', nombre: 'Local 1' }] }),
    })

    render(
      <LocationProvider>
        <TestConsumer />
      </LocationProvider>,
    )

    expect(screen.getByTestId('selected')).toHaveTextContent('loc-1')
  })

  it('no selecciona nada si el usuario no tiene locales autorizados', () => {
    mockUseAuth.mockReturnValue({ me: makeMe({ locations: [] }) })

    render(
      <LocationProvider>
        <TestConsumer />
      </LocationProvider>,
    )

    expect(screen.getByTestId('selected')).toHaveTextContent('none')
  })
})
