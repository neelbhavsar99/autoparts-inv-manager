export const DEFAULT_TAX_RATE = 13;
export const VALID_INVOICE_STATUSES = ['pending', 'paid', 'unpaid', 'partial'] as const;

export type InvoiceStatus = (typeof VALID_INVOICE_STATUSES)[number];

export interface CalculableLineItem {
  product_name?: string;
  quantity: number;
  unit_price: number;
}

export interface InvoiceDraft {
  customerId: number | null;
  lineItems: CalculableLineItem[];
  taxRate?: number;
  invoiceDate?: string;
  status?: string;
}

export interface InvoiceValidationError {
  field: string;
  message: string;
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

export function roundCurrency(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export function calculateLineTotal(quantity: number, unitPrice: number): number {
  return roundCurrency(quantity * unitPrice);
}

export function calculateSubtotal(lineItems: CalculableLineItem[]): number {
  const subtotal = lineItems.reduce(
    (sum, item) => sum + calculateLineTotal(item.quantity, item.unit_price),
    0
  );
  return roundCurrency(subtotal);
}

export function calculateTax(subtotal: number, taxRate: number = DEFAULT_TAX_RATE): number {
  return roundCurrency(subtotal * taxRate / 100);
}

export function calculateTotal(subtotal: number, taxRate: number = DEFAULT_TAX_RATE): number {
  return roundCurrency(subtotal + calculateTax(subtotal, taxRate));
}

export function isValidInvoiceDate(value: string): boolean {
  if (!value || typeof value !== 'string') {
    return false;
  }

  const trimmed = value.trim();
  if (!/^\d{4}-\d{2}-\d{2}(?:[T\s].*)?$/.test(trimmed)) {
    return false;
  }

  const parsed = new Date(trimmed);
  return !Number.isNaN(parsed.getTime());
}

export function validateInvoiceDraft(draft: InvoiceDraft): InvoiceValidationError[] {
  const errors: InvoiceValidationError[] = [];

  if (!draft.customerId || !Number.isInteger(draft.customerId) || draft.customerId <= 0) {
    errors.push({ field: 'customer_id', message: 'A valid customer is required' });
  }

  if (!Array.isArray(draft.lineItems) || draft.lineItems.length === 0) {
    errors.push({ field: 'line_items', message: 'At least one line item is required' });
  } else {
    draft.lineItems.forEach((item, index) => {
      if (!item.product_name || !item.product_name.trim()) {
        errors.push({
          field: `line_items[${index}].product_name`,
          message: 'Product name is required for all line items',
        });
      }

      if (!isFiniteNumber(item.quantity) || item.quantity <= 0) {
        errors.push({
          field: `line_items[${index}].quantity`,
          message: 'Quantity must be a finite number greater than 0',
        });
      }

      if (!isFiniteNumber(item.unit_price) || item.unit_price < 0) {
        errors.push({
          field: `line_items[${index}].unit_price`,
          message: 'Unit price must be a finite number greater than or equal to 0',
        });
      }
    });
  }

  const taxRate = draft.taxRate ?? DEFAULT_TAX_RATE;
  if (!isFiniteNumber(taxRate) || taxRate < 0 || taxRate > 100) {
    errors.push({
      field: 'tax_rate',
      message: 'Tax rate must be a finite number between 0 and 100',
    });
  }

  if (draft.status !== undefined && !VALID_INVOICE_STATUSES.includes(draft.status as InvoiceStatus)) {
    errors.push({
      field: 'status',
      message: 'Status must be pending, paid, unpaid, or partial',
    });
  }

  if (draft.invoiceDate !== undefined && !isValidInvoiceDate(draft.invoiceDate)) {
    errors.push({
      field: 'invoice_date',
      message: 'Invoice date must be a valid date string',
    });
  }

  return errors;
}
