import { describe, expect, it } from 'vitest'
import { groupPermissions, PERMISSIONS_CATALOG } from './permissions'

describe('PERMISSIONS_CATALOG', () => {
  it('tiene los 31 códigos reales del catálogo vivo del backend (24 Módulo 01 + 7 Módulo 02)', () => {
    expect(PERMISSIONS_CATALOG).toHaveLength(31)
  })

  it('no tiene códigos duplicados', () => {
    const codes = PERMISSIONS_CATALOG.map((p) => p.code)
    expect(new Set(codes).size).toBe(codes.length)
  })
})

describe('groupPermissions', () => {
  it('agrupa por entidad preservando el orden de aparición', () => {
    const groups = groupPermissions()
    const groupNames = groups.map((g) => g.group)
    expect(groupNames[0]).toBe('Usuarios')
    expect(new Set(groupNames).size).toBe(groupNames.length)
  })

  it('cada permiso aparece exactamente una vez en el total agrupado', () => {
    const groups = groupPermissions()
    const total = groups.reduce((sum, g) => sum + g.permissions.length, 0)
    expect(total).toBe(PERMISSIONS_CATALOG.length)
  })

  it('agrupa medios de pago y terminales bajo el mismo grupo (mismo `modulo` en el backend)', () => {
    const groups = groupPermissions()
    const mediosDePago = groups.find((g) => g.group === 'Medios de pago y terminales')
    expect(mediosDePago?.permissions.map((p) => p.code)).toEqual([
      'payment_methods.view',
      'payment_methods.manage',
      'pos_terminals.view',
      'pos_terminals.manage',
    ])
  })

  it('agrupa los 7 códigos del Módulo 02 bajo Órdenes / Ítems de orden', () => {
    const groups = groupPermissions()
    const ordenes = groups.find((g) => g.group === 'Órdenes')
    const itemsDeOrden = groups.find((g) => g.group === 'Ítems de orden')
    expect(ordenes?.permissions.map((p) => p.code)).toEqual(['orders.create', 'orders.view', 'orders.cancel'])
    expect(itemsDeOrden?.permissions.map((p) => p.code)).toEqual([
      'order_items.manage',
      'order_items.update_kitchen_status',
      'order_items.deliver',
      'order_items.cancel_in_progress',
    ])
  })
})
