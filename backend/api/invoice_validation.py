"""Strict validation helpers for invoice create and update payloads."""
from __future__ import annotations

import math
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from flask import jsonify, request

DEFAULT_TAX_RATE = 13.0
DEFAULT_STATUS = 'pending'
VALID_STATUSES = frozenset({'pending', 'paid', 'unpaid', 'partial'})


def validation_error_response(errors, message='Invalid invoice payload'):
    """Return a structured 400 JSON response."""
    return jsonify({
        'error': message,
        'errors': errors,
    }), 400


def parse_json_object():
    """
    Parse the request body as a JSON object.

    Missing, empty, non-JSON, malformed, or non-object bodies return a 400
    response instead of raising or producing a 500.
    """
    if not request.data:
        return None, validation_error_response(
            [{'field': 'body', 'message': 'Request body must be a JSON object'}],
            message='Missing or malformed JSON payload',
        )

    if not request.is_json:
        return None, validation_error_response(
            [{'field': 'body', 'message': 'Content-Type must be application/json'}],
            message='Missing or malformed JSON payload',
        )

    data = request.get_json(silent=True)
    if data is None:
        return None, validation_error_response(
            [{'field': 'body', 'message': 'Request body contains malformed JSON'}],
            message='Missing or malformed JSON payload',
        )

    if not isinstance(data, dict):
        return None, validation_error_response(
            [{'field': 'body', 'message': 'JSON payload must be an object'}],
            message='Missing or malformed JSON payload',
        )

    return data, None


def parse_finite_number(value):
    """Parse a finite int/float (or numeric string). Reject bool, NaN, and inf."""
    if isinstance(value, bool) or value is None:
        return None

    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            number = float(stripped)
        except ValueError:
            return None
    else:
        return None

    if not math.isfinite(number):
        return None
    return number


def parse_positive_int(value):
    """Parse a positive integer customer/id value. Reject bools and fractions."""
    if isinstance(value, bool) or value is None:
        return None

    if isinstance(value, int):
        return value if value > 0 else None

    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer() or value <= 0:
            return None
        return int(value)

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped.isdigit():
            return None
        parsed = int(stripped)
        return parsed if parsed > 0 else None

    return None


def parse_invoice_date(value):
    """Parse an ISO date or datetime string. Return None when invalid."""
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    if text.endswith('Z'):
        text = text[:-1] + '+00:00'

    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _optional_string(data, field, errors, default=''):
    if field not in data or data[field] is None:
        return default
    if not isinstance(data[field], str):
        errors.append({'field': field, 'message': f'{field} must be a string'})
        return default
    return data[field].strip()


def validate_line_items(line_items, errors, required=True):
    """Validate line items and return normalized items, or None on failure."""
    if line_items is None:
        if required:
            errors.append({'field': 'line_items', 'message': 'At least one line item is required'})
        return None

    if not isinstance(line_items, list):
        errors.append({'field': 'line_items', 'message': 'line_items must be an array'})
        return None

    if len(line_items) == 0:
        errors.append({'field': 'line_items', 'message': 'At least one line item is required'})
        return None

    normalized = []
    for index, item in enumerate(line_items):
        prefix = f'line_items[{index}]'
        if not isinstance(item, dict):
            errors.append({'field': prefix, 'message': 'Each line item must be an object'})
            continue

        product_name = item.get('product_name')
        if not isinstance(product_name, str) or not product_name.strip():
            errors.append({
                'field': f'{prefix}.product_name',
                'message': 'Product name is required for all line items',
            })

        quantity = parse_finite_number(item.get('quantity'))
        if quantity is None:
            errors.append({
                'field': f'{prefix}.quantity',
                'message': 'Quantity must be a finite number greater than 0',
            })
        elif quantity <= 0:
            errors.append({
                'field': f'{prefix}.quantity',
                'message': 'Quantity must be greater than 0',
            })

        unit_price = parse_finite_number(item.get('unit_price'))
        if unit_price is None:
            errors.append({
                'field': f'{prefix}.unit_price',
                'message': 'Unit price must be a finite number greater than or equal to 0',
            })
        elif unit_price < 0:
            errors.append({
                'field': f'{prefix}.unit_price',
                'message': 'Unit price must be greater than or equal to 0',
            })

        if (
            isinstance(product_name, str)
            and product_name.strip()
            and quantity is not None
            and quantity > 0
            and unit_price is not None
            and unit_price >= 0
        ):
            normalized.append({
                'product_name': product_name.strip(),
                'quantity': quantity,
                'unit_price': unit_price,
            })

    return normalized if not errors else None


def validate_tax_rate(value, errors, field='tax_rate'):
    """Validate tax_rate is a finite number between 0 and 100 inclusive."""
    tax_rate = parse_finite_number(value)
    if tax_rate is None:
        errors.append({
            'field': field,
            'message': 'tax_rate must be a finite number between 0 and 100',
        })
        return None
    if tax_rate < 0 or tax_rate > 100:
        errors.append({
            'field': field,
            'message': 'tax_rate must be between 0 and 100',
        })
        return None
    return tax_rate


def validate_status(value, errors):
    if not isinstance(value, str) or value not in VALID_STATUSES:
        errors.append({
            'field': 'status',
            'message': f'status must be one of: {", ".join(sorted(VALID_STATUSES))}',
        })
        return None
    return value


def _to_decimal(value):
    return Decimal(str(value))


def calculate_invoice_totals(line_items, tax_rate):
    """Calculate rounded subtotal, tax amount, total, and per-line totals."""
    normalized_items = []
    subtotal = Decimal('0.00')
    for item in line_items:
        line_total = (_to_decimal(item['quantity']) * _to_decimal(item['unit_price'])).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )
        subtotal += line_total
        normalized_items.append({**item, 'line_total': float(line_total)})

    subtotal = subtotal.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    tax_amount = (subtotal * _to_decimal(tax_rate) / Decimal('100')).quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP,
    )
    total = (subtotal + tax_amount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return {
        'line_items': normalized_items,
        'subtotal': float(subtotal),
        'tax_rate': tax_rate,
        'tax_amount': float(tax_amount),
        'total': float(total),
    }


def validate_create_payload(data):
    """Validate a full invoice create payload. Returns (normalized, errors)."""
    errors = []

    customer_id = None
    if 'customer_id' not in data or data.get('customer_id') in (None, ''):
        errors.append({'field': 'customer_id', 'message': 'customer_id is required'})
    else:
        customer_id = parse_positive_int(data.get('customer_id'))
        if customer_id is None:
            errors.append({'field': 'customer_id', 'message': 'customer_id must be a positive integer'})

    line_items = validate_line_items(data.get('line_items'), errors, required=True)

    if 'tax_rate' in data and data.get('tax_rate') is not None:
        tax_rate = validate_tax_rate(data.get('tax_rate'), errors)
    else:
        tax_rate = DEFAULT_TAX_RATE

    if 'status' in data and data.get('status') is not None:
        status = validate_status(data.get('status'), errors)
    else:
        status = DEFAULT_STATUS

    invoice_date = None
    if 'invoice_date' in data and data.get('invoice_date') not in (None, ''):
        invoice_date = parse_invoice_date(data.get('invoice_date'))
        if invoice_date is None:
            errors.append({
                'field': 'invoice_date',
                'message': 'invoice_date must be a valid ISO date string',
            })

    notes = _optional_string(data, 'notes', errors)
    reference = _optional_string(data, 'reference', errors)
    salesperson = _optional_string(data, 'salesperson', errors)
    payment_terms = _optional_string(data, 'payment_terms', errors, default='COD CASH ONLY')

    if errors:
        return None, errors

    totals = calculate_invoice_totals(line_items, tax_rate)
    return {
        'customer_id': customer_id,
        'line_items': totals['line_items'],
        'tax_rate': tax_rate,
        'status': status,
        'invoice_date': invoice_date,
        'notes': notes,
        'reference': reference,
        'salesperson': salesperson,
        'payment_terms': payment_terms or 'COD CASH ONLY',
        'subtotal': totals['subtotal'],
        'tax_amount': totals['tax_amount'],
        'total': totals['total'],
    }, []


def validate_update_payload(data):
    """
    Validate an invoice update payload.

    Partial updates are allowed so status/notes changes from the UI keep working.
    Any provided field is validated with the same rules as create.
    """
    errors = []
    normalized = {}

    if 'customer_id' in data:
        if data.get('customer_id') in (None, ''):
            errors.append({'field': 'customer_id', 'message': 'customer_id is required'})
        else:
            customer_id = parse_positive_int(data.get('customer_id'))
            if customer_id is None:
                errors.append({'field': 'customer_id', 'message': 'customer_id must be a positive integer'})
            else:
                normalized['customer_id'] = customer_id

    if 'line_items' in data:
        line_items = validate_line_items(data.get('line_items'), errors, required=True)
        if line_items is not None:
            normalized['line_items'] = line_items

    if 'tax_rate' in data:
        tax_rate = validate_tax_rate(data.get('tax_rate'), errors)
        if tax_rate is not None:
            normalized['tax_rate'] = tax_rate

    if 'status' in data:
        status = validate_status(data.get('status'), errors)
        if status is not None:
            normalized['status'] = status

    if 'invoice_date' in data:
        if data.get('invoice_date') in (None, ''):
            errors.append({
                'field': 'invoice_date',
                'message': 'invoice_date must be a valid ISO date string',
            })
        else:
            invoice_date = parse_invoice_date(data.get('invoice_date'))
            if invoice_date is None:
                errors.append({
                    'field': 'invoice_date',
                    'message': 'invoice_date must be a valid ISO date string',
                })
            else:
                normalized['invoice_date'] = invoice_date

    for field in ('notes', 'reference', 'salesperson', 'payment_terms'):
        if field in data:
            if data[field] is None:
                normalized[field] = ''
            elif not isinstance(data[field], str):
                errors.append({'field': field, 'message': f'{field} must be a string'})
            else:
                normalized[field] = data[field].strip()

    if errors:
        return None, errors
    return normalized, []
