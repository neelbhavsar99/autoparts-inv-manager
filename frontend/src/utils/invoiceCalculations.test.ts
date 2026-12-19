import { describe, expect, it } from 'vitest';
import {
  calculateLineTotal,
  calculateSubtotal,
  calculateTax,
  calculateTotal,
  DEFAULT_TAX_RATE,
  validateInvoiceDraft,
} from './invoiceCalculations';

const validItems = [
  { product_name: 'Brake Pads', quantity: 2, unit_price: 40 },
  { product_name: 'Oil Filter', quantity: 1, unit_price: 15.5 },
];

describe('invoice calculations', () => {
  it('calculates line totals, subtotal, tax, and invoice total', () => {
    expect(calculateLineTotal(2, 40)).toBe(80);
    expect(calculateSubtotal(validItems)).toBe(95.5);
    expect(calculateTax(95.5, DEFAULT_TAX_RATE)).toBe(12.42);
    expect(calculateTotal(95.5, DEFAULT_TAX_RATE)).toBe(107.92);
  });

  it('supports a custom tax rate including 0 and 100', () => {
    expect(calculateTax(95.5, 0)).toBe(0);
    expect(calculateTotal(95.5, 0)).toBe(95.5);
    expect(calculateTax(95.5, 100)).toBe(95.5);
    expect(calculateTotal(95.5, 100)).toBe(191);
  });

  it('allows a zero unit price', () => {
    expect(calculateSubtotal([{ product_name: 'Warranty', quantity: 3, unit_price: 0 }])).toBe(0);
  });
});

describe('invoice validation', () => {
  it('accepts a complete valid draft', () => {
    expect(
      validateInvoiceDraft({
        customerId: 7,
        lineItems: validItems,
        taxRate: 13,
        invoiceDate: '2026-04-15',
        status: 'pending',
      })
    ).toEqual([]);
  });

  it('requires a customer and at least one line item', () => {
    const errors = validateInvoiceDraft({
      customerId: null,
      lineItems: [],
    });

    expect(errors.map((error) => error.field)).toEqual(
      expect.arrayContaining(['customer_id', 'line_items'])
    );
  });

  it('rejects zero or negative quantities', () => {
    const zeroErrors = validateInvoiceDraft({
      customerId: 1,
      lineItems: [{ product_name: 'Pads', quantity: 0, unit_price: 10 }],
    });
    const negativeErrors = validateInvoiceDraft({
      customerId: 1,
      lineItems: [{ product_name: 'Pads', quantity: -1, unit_price: 10 }],
    });

    expect(zeroErrors.some((error) => error.field === 'line_items[0].quantity')).toBe(true);
    expect(negativeErrors.some((error) => error.field === 'line_items[0].quantity')).toBe(true);
  });

  it('rejects negative unit prices and non-finite numbers', () => {
    const negativePrice = validateInvoiceDraft({
      customerId: 1,
      lineItems: [{ product_name: 'Pads', quantity: 1, unit_price: -0.5 }],
    });
    const infiniteQty = validateInvoiceDraft({
      customerId: 1,
      lineItems: [{ product_name: 'Pads', quantity: Number.POSITIVE_INFINITY, unit_price: 10 }],
    });

    expect(negativePrice.some((error) => error.field === 'line_items[0].unit_price')).toBe(true);
    expect(infiniteQty.some((error) => error.field === 'line_items[0].quantity')).toBe(true);
  });

  it('rejects out-of-range tax rates, invalid statuses, and invalid dates', () => {
    const errors = validateInvoiceDraft({
      customerId: 1,
      lineItems: validItems,
      taxRate: 140,
      status: 'shipped',
      invoiceDate: '15/04/2026',
    });

    expect(errors.map((error) => error.field)).toEqual(
      expect.arrayContaining(['tax_rate', 'status', 'invoice_date'])
    );
  });
});
