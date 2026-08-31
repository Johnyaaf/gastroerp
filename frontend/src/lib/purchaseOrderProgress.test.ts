import { describe, expect, it } from 'vitest'
import type { PurchaseItemResponse, PurchaseReceiptItemResponse } from '@/api/types'
import { calculatePurchaseOrderProgress } from './purchaseOrderProgress'

function purchaseItem(id: string, ingredient_id: string, cantidad_pedida: string): PurchaseItemResponse {
  return {
    id,
    purchase_order_id: 'po-1',
    ingredient_id,
    cantidad_pedida,
    costo_unitario_estimado: '500',
  }
}

function receiptItem(
  id: string,
  purchase_id: string,
  ingredient_id: string,
  cantidad_recibida: string,
): PurchaseReceiptItemResponse {
  return {
    id,
    purchase_id,
    ingredient_id,
    cantidad_recibida,
    costo_unitario_real: '500',
    cantidad_devuelta: '0',
  }
}

describe('calculatePurchaseOrderProgress', () => {
  it('sin ninguna recepción: pedida = cantidad_pedida, recibida = 0, pendiente = pedida', () => {
    const items = [purchaseItem('pi-1', 'ing-harina', '20')]
    const result = calculatePurchaseOrderProgress(items, [])

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 20, recibida: 0, pendiente: 20 }])
  })

  it('suma cantidad_recibida de VARIAS purchases distintas vinculadas a la misma orden', () => {
    // Caso central del cálculo: dos recepciones separadas (dos `purchases`
    // distintas, cada una con su propio receipt_item) sobre el mismo
    // ingrediente deben sumarse — si el cruce solo leyera la primera
    // `purchase`, este test lo expondría.
    const items = [purchaseItem('pi-1', 'ing-harina', '20')]
    const receiptItems = [
      receiptItem('ri-1', 'purchase-1', 'ing-harina', '6'),
      receiptItem('ri-2', 'purchase-2', 'ing-harina', '4'),
    ]

    const result = calculatePurchaseOrderProgress(items, receiptItems)

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 20, recibida: 10, pendiente: 10 }])
  })

  it('recepción que cubre exactamente lo pedido: pendiente = 0', () => {
    const items = [purchaseItem('pi-1', 'ing-harina', '20')]
    const receiptItems = [receiptItem('ri-1', 'purchase-1', 'ing-harina', '20')]

    const result = calculatePurchaseOrderProgress(items, receiptItems)

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 20, recibida: 20, pendiente: 0 }])
  })

  it('sobre-recepción: pendiente queda negativo, no se trunca en 0', () => {
    const items = [purchaseItem('pi-1', 'ing-harina', '20')]
    const receiptItems = [receiptItem('ri-1', 'purchase-1', 'ing-harina', '25')]

    const result = calculatePurchaseOrderProgress(items, receiptItems)

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 20, recibida: 25, pendiente: -5 }])
  })

  it('múltiples ingredientes: cada uno se agrupa y calcula por separado, sin mezclarse', () => {
    const items = [
      purchaseItem('pi-1', 'ing-harina', '20'),
      purchaseItem('pi-2', 'ing-azucar', '5'),
    ]
    const receiptItems = [
      receiptItem('ri-1', 'purchase-1', 'ing-harina', '10'),
      receiptItem('ri-2', 'purchase-1', 'ing-azucar', '5'),
      receiptItem('ri-3', 'purchase-2', 'ing-harina', '10'),
    ]

    const result = calculatePurchaseOrderProgress(items, receiptItems)

    expect(result).toHaveLength(2)
    expect(result.find((r) => r.ingredient_id === 'ing-harina')).toEqual({
      ingredient_id: 'ing-harina',
      pedida: 20,
      recibida: 20,
      pendiente: 0,
    })
    expect(result.find((r) => r.ingredient_id === 'ing-azucar')).toEqual({
      ingredient_id: 'ing-azucar',
      pedida: 5,
      recibida: 5,
      pendiente: 0,
    })
  })

  it('receipt_items de un ingrediente que NO está en purchase_items no aparece en el resultado', () => {
    // Recepción de un ingrediente ajeno a la orden (edge case real, no
    // bloqueado por el backend) -- no debe inventar una fila de progreso
    // para algo que la orden nunca pidió.
    const items = [purchaseItem('pi-1', 'ing-harina', '20')]
    const receiptItems = [receiptItem('ri-1', 'purchase-1', 'ing-ajeno', '5')]

    const result = calculatePurchaseOrderProgress(items, receiptItems)

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 20, recibida: 0, pendiente: 20 }])
  })

  it('dos purchase_items del mismo ingrediente en la misma orden: cantidad_pedida se suma', () => {
    const items = [purchaseItem('pi-1', 'ing-harina', '20'), purchaseItem('pi-2', 'ing-harina', '5')]
    const result = calculatePurchaseOrderProgress(items, [])

    expect(result).toEqual([{ ingredient_id: 'ing-harina', pedida: 25, recibida: 0, pendiente: 25 }])
  })

  it('sin ítems pedidos: resultado vacío', () => {
    expect(calculatePurchaseOrderProgress([], [])).toEqual([])
  })
})
