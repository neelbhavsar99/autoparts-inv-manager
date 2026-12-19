"""
Invoices API endpoints
"""
from flask import Blueprint, request, jsonify, send_file
from auth import token_required
from datetime import datetime
from models import get_db, Invoice, InvoiceLineItem, Customer, BusinessInfo
from services.pdf_service import generate_invoice_pdf
from api.invoice_validation import (
    calculate_invoice_totals,
    parse_json_object,
    validate_create_payload,
    validate_update_payload,
    validation_error_response,
)
import io

invoices_bp = Blueprint('invoices', __name__)

def generate_invoice_number(db, user_id):
    """Generate invoice number in format YYYYMMDD-001"""
    today = datetime.utcnow().strftime('%Y%m%d')
    prefix = f"{today}-"
    
    # Find max invoice number for today
    last_invoice = db.query(Invoice).filter(
        Invoice.user_id == user_id,
        Invoice.invoice_number.like(f"{prefix}%")
    ).order_by(Invoice.invoice_number.desc()).first()
    
    if last_invoice:
        # Extract sequence number and increment
        last_seq = int(last_invoice.invoice_number.split('-')[1])
        new_seq = last_seq + 1
    else:
        new_seq = 1
    
    return f"{prefix}{new_seq:03d}"


@invoices_bp.route('', methods=['GET'])
@token_required
def list_invoices(user):
    """List invoices with optional filters"""
    db = get_db()
    try:
        query = db.query(Invoice).filter_by(user_id=user.id)
        
        # Filter by date range
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        if start_date:
            query = query.filter(Invoice.invoice_date >= datetime.fromisoformat(start_date))
        if end_date:
            query = query.filter(Invoice.invoice_date <= datetime.fromisoformat(end_date))
        
        # Filter by customer
        customer_id = request.args.get('customer_id')
        if customer_id:
            query = query.filter_by(customer_id=int(customer_id))
        
        # Filter by status
        status = request.args.get('status')
        if status:
            query = query.filter_by(status=status)
        
        # Pagination
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
        
        invoices = query.order_by(Invoice.date.desc()).offset((page - 1) * per_page).limit(per_page).all()
        total = query.count()
        
        return jsonify({
            'data': [{
                'id': inv.id,
                'invoice_number': inv.invoice_number,
                'invoice_date': inv.date.isoformat(),
                'customer_name': inv.customer.name,
                'customer_id': inv.customer_id,
                'total': inv.total,
                'status': inv.status,
                'notes': inv.notes
            } for inv in invoices],
            'total': total,
            'page': page,
            'per_page': per_page
        }), 200
    finally:
        db.close()


@invoices_bp.route('/<int:invoice_id>', methods=['GET'])
@token_required
def get_invoice(user, invoice_id):
    """Get invoice details with line items"""
    db = get_db()
    try:
        invoice = db.query(Invoice).filter_by(id=invoice_id, user_id=user.id).first()
        
        if not invoice:
            return jsonify({'error': 'Invoice not found'}), 404
        
        return jsonify({
            'id': invoice.id,
            'invoice_number': invoice.invoice_number,
            'invoice_date': invoice.date.isoformat(),
            'customer': {
                'id': invoice.customer.id,
                'name': invoice.customer.name,
                'address': invoice.customer.address,
                'phone': invoice.customer.phone,
                'email': invoice.customer.email
            },
            'line_items': [{
                'id': item.id,
                'product_name': item.description,
                'part_number': '',  # Not in current model
                'quantity': item.quantity,
                'unit_price': item.unit_price,
                'line_total': item.total
            } for item in invoice.items],
            'subtotal': invoice.subtotal,
            'tax_rate': invoice.tax_percent,
            'tax_amount': invoice.tax_amount,
            'total': invoice.total,
            'status': invoice.status,
            'notes': invoice.notes,
            'reference': invoice.reference,
            'salesperson': invoice.salesperson,
            'payment_terms': invoice.payment_terms
        }), 200
    finally:
        db.close()


@invoices_bp.route('', methods=['POST'])
@token_required
def create_invoice(user):
    """Create a new invoice after strictly validating the payload."""
    # Security: Check record limit (500 invoices max per user)
    db = get_db()
    try:
        current_count = db.query(Invoice).filter_by(user_id=user.id).count()
        if current_count >= 500:
            return jsonify({'error': 'Invoice limit reached (500 max). Please contact support.'}), 429
    finally:
        db.close()

    data, error_response = parse_json_object()
    if error_response:
        return error_response

    payload, errors = validate_create_payload(data)
    if errors:
        return validation_error_response(errors)

    db = get_db()
    try:
        # Verify customer exists and belongs to the authenticated user
        customer = db.query(Customer).filter_by(id=payload['customer_id'], user_id=user.id).first()
        if not customer:
            return jsonify({'error': 'Customer not found'}), 404

        invoice_number = generate_invoice_number(db, user.id)
        invoice_date = payload['invoice_date'] or datetime.utcnow()

        invoice = Invoice(
            user_id=user.id,
            customer_id=payload['customer_id'],
            invoice_number=invoice_number,
            date=invoice_date,
            subtotal=payload['subtotal'],
            tax_percent=payload['tax_rate'],
            tax_amount=payload['tax_amount'],
            total=payload['total'],
            status=payload['status'],
            notes=payload['notes'],
            reference=payload['reference'],
            salesperson=payload['salesperson'],
            payment_terms=payload['payment_terms']
        )
        db.add(invoice)
        db.flush()

        for item in payload['line_items']:
            db.add(InvoiceLineItem(
                invoice_id=invoice.id,
                description=item['product_name'],
                quantity=item['quantity'],
                unit_price=item['unit_price'],
                total=item['line_total']
            ))

        db.commit()
        db.refresh(invoice)

        return jsonify({
            'message': 'Invoice created successfully',
            'data': {
                'id': invoice.id,
                'invoice_number': invoice.invoice_number,
                'subtotal': invoice.subtotal,
                'tax_rate': invoice.tax_percent,
                'tax_amount': invoice.tax_amount,
                'total': invoice.total
            }
        }), 201
    except Exception:
        db.rollback()
        return jsonify({'error': 'Failed to create invoice'}), 500
    finally:
        db.close()


@invoices_bp.route('/<int:invoice_id>', methods=['PUT'])
@token_required
def update_invoice(user, invoice_id):
    """Update an invoice after strictly validating any provided fields."""
    data, error_response = parse_json_object()
    if error_response:
        return error_response

    payload, errors = validate_update_payload(data)
    if errors:
        return validation_error_response(errors)

    db = get_db()
    try:
        invoice = db.query(Invoice).filter_by(id=invoice_id, user_id=user.id).first()

        if not invoice:
            return jsonify({'error': 'Invoice not found'}), 404

        if 'customer_id' in payload:
            customer = db.query(Customer).filter_by(
                id=payload['customer_id'],
                user_id=user.id
            ).first()
            if not customer:
                return jsonify({'error': 'Customer not found'}), 404
            invoice.customer_id = payload['customer_id']

        if 'status' in payload:
            invoice.status = payload['status']

        if 'notes' in payload:
            invoice.notes = payload['notes']

        if 'reference' in payload:
            invoice.reference = payload['reference']

        if 'salesperson' in payload:
            invoice.salesperson = payload['salesperson']

        if 'payment_terms' in payload:
            invoice.payment_terms = payload['payment_terms']

        if 'invoice_date' in payload:
            invoice.date = payload['invoice_date']

        if 'line_items' in payload:
            for existing_item in list(invoice.items):
                db.delete(existing_item)
            db.flush()

            tax_rate = payload.get('tax_rate', invoice.tax_percent if invoice.tax_percent is not None else 13.0)
            totals = calculate_invoice_totals(payload['line_items'], tax_rate)
            for item in totals['line_items']:
                db.add(InvoiceLineItem(
                    invoice_id=invoice.id,
                    description=item['product_name'],
                    quantity=item['quantity'],
                    unit_price=item['unit_price'],
                    total=item['line_total']
                ))
            invoice.subtotal = totals['subtotal']
            invoice.tax_percent = totals['tax_rate']
            invoice.tax_amount = totals['tax_amount']
            invoice.total = totals['total']
        elif 'tax_rate' in payload:
            existing_items = [{
                'product_name': item.description,
                'quantity': item.quantity,
                'unit_price': item.unit_price,
            } for item in invoice.items]
            totals = calculate_invoice_totals(existing_items, payload['tax_rate'])
            invoice.tax_percent = totals['tax_rate']
            invoice.tax_amount = totals['tax_amount']
            invoice.total = totals['total']
            invoice.subtotal = totals['subtotal']

        db.commit()

        return jsonify({'message': 'Invoice updated successfully'}), 200
    except Exception:
        db.rollback()
        return jsonify({'error': 'Failed to update invoice'}), 500
    finally:
        db.close()

@invoices_bp.route('/<int:invoice_id>', methods=['DELETE'])
@token_required
def delete_invoice(user, invoice_id):
    """Delete invoice and all line items"""
    db = get_db()
    try:
        invoice = db.query(Invoice).filter_by(id=invoice_id, user_id=user.id).first()
        if not invoice:
            return jsonify({'error': 'Invoice not found'}), 404
        
        db.delete(invoice)  # Cascade will delete line items
        db.commit()
        return jsonify({'message': 'Invoice deleted successfully'}), 200
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@invoices_bp.route('/<int:invoice_id>/pdf', methods=['GET'])
@token_required
def download_invoice_pdf(user, invoice_id):
    """Generate and download invoice PDF"""
    db = get_db()
    try:
        invoice = db.query(Invoice).filter_by(id=invoice_id, user_id=user.id).first()
        
        if not invoice:
            return jsonify({'error': 'Invoice not found'}), 404
        
        # Get business info
        business = db.query(BusinessInfo).filter_by(user_id=user.id).first()
        if not business:
            return jsonify({'error': 'Business info not configured'}), 400
        
        # Generate PDF
        pdf_buffer = generate_invoice_pdf(invoice, business)
        
        return send_file(
            pdf_buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f"Invoice_{invoice.invoice_number}.pdf"
        )
    finally:
        db.close()
