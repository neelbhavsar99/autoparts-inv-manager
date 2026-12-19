"""Invoice create/update payload validation and total calculation tests."""
from tests.conftest import (
    auth_header,
    create_customer_for_user,
    create_invoice_for_user,
)


def _valid_payload(customer_id, **overrides):
    payload = {
        'customer_id': customer_id,
        'invoice_date': '2026-04-15',
        'tax_rate': 13,
        'status': 'pending',
        'line_items': [
            {'product_name': 'Brake Pads', 'quantity': 2, 'unit_price': 40.0},
            {'product_name': 'Oil Filter', 'quantity': 1, 'unit_price': 15.5},
        ],
        'notes': 'Rush order',
    }
    payload.update(overrides)
    return payload


def _assert_structured_400(response):
    assert response.status_code == 400
    body = response.get_json()
    assert isinstance(body, dict)
    assert body.get('error')
    assert isinstance(body.get('errors'), list)
    assert body['errors']
    assert all('field' in item and 'message' in item for item in body['errors'])
    return body


def test_create_invoice_calculates_subtotal_tax_and_total(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id, 'Calc Customer')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id),
    )

    assert response.status_code == 201
    created = response.get_json()['data']
    # 2 * 40.00 + 1 * 15.50 = 95.50; tax 13% = 12.42; total = 107.92
    assert created['subtotal'] == 95.50
    assert created['tax_rate'] == 13
    assert created['tax_amount'] == 12.42
    assert created['total'] == 107.92

    detail = client.get(f"/api/invoices/{created['id']}", headers=auth_header(user_token))
    assert detail.status_code == 200
    invoice = detail.get_json()
    assert invoice['subtotal'] == 95.50
    assert invoice['tax_amount'] == 12.42
    assert invoice['total'] == 107.92
    assert invoice['line_items'][0]['line_total'] == 80.0
    assert invoice['line_items'][1]['line_total'] == 15.5


def test_create_invoice_accepts_zero_unit_price_and_custom_tax_rate(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id, 'Zero Price Customer')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(
            customer.id,
            tax_rate=0,
            line_items=[{'product_name': 'Warranty Item', 'quantity': 3, 'unit_price': 0}],
        ),
    )

    assert response.status_code == 201
    created = response.get_json()['data']
    assert created['subtotal'] == 0
    assert created['tax_rate'] == 0
    assert created['tax_amount'] == 0
    assert created['total'] == 0


def test_create_invoice_defaults_tax_rate_to_thirteen_percent(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id, 'Default Tax Customer')
    payload = _valid_payload(customer.id)
    payload.pop('tax_rate')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=payload,
    )

    assert response.status_code == 201
    created = response.get_json()['data']
    assert created['tax_rate'] == 13.0
    assert created['tax_amount'] == 12.42
    assert created['total'] == 107.92


def test_create_invoice_rejects_missing_json_body(client, user_token):
    response = client.post('/api/invoices', headers=auth_header(user_token))
    _assert_structured_400(response)


def test_create_invoice_rejects_malformed_json(client, user_token):
    response = client.post(
        '/api/invoices',
        headers={**auth_header(user_token), 'Content-Type': 'application/json'},
        data='{"customer_id": 1, "line_items": [',
    )
    _assert_structured_400(response)


def test_create_invoice_rejects_non_object_json(client, user_token):
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=['not', 'an', 'object'],
    )
    _assert_structured_400(response)


def test_create_invoice_requires_customer_id(client, user_token):
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json={
            'line_items': [{'product_name': 'Pads', 'quantity': 1, 'unit_price': 10}],
        },
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'customer_id' for error in body['errors'])


def test_create_invoice_rejects_another_users_customer(client, other_user, user_token):
    foreign_customer = create_customer_for_user(other_user.id, 'Foreign Customer')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(foreign_customer.id),
    )
    assert response.status_code == 404
    assert response.get_json()['error'] == 'Customer not found'


def test_create_invoice_rejects_unknown_customer(client, user_token):
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(999999),
    )
    assert response.status_code == 404
    assert response.get_json()['error'] == 'Customer not found'


def test_create_invoice_rejects_empty_line_items(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id, line_items=[]),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items' for error in body['errors'])


def test_create_invoice_rejects_missing_line_items(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    payload = _valid_payload(customer.id)
    payload.pop('line_items')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=payload,
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items' for error in body['errors'])


def test_create_invoice_rejects_zero_quantity(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(
            customer.id,
            line_items=[{'product_name': 'Pads', 'quantity': 0, 'unit_price': 10}],
        ),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items[0].quantity' for error in body['errors'])


def test_create_invoice_rejects_negative_quantity(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(
            customer.id,
            line_items=[{'product_name': 'Pads', 'quantity': -2, 'unit_price': 10}],
        ),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items[0].quantity' for error in body['errors'])


def test_create_invoice_rejects_non_finite_quantity(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(
            customer.id,
            line_items=[{'product_name': 'Pads', 'quantity': 'abc', 'unit_price': 10}],
        ),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items[0].quantity' for error in body['errors'])


def test_create_invoice_rejects_negative_unit_price(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(
            customer.id,
            line_items=[{'product_name': 'Pads', 'quantity': 1, 'unit_price': -0.01}],
        ),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items[0].unit_price' for error in body['errors'])


def test_create_invoice_rejects_tax_rate_below_zero(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id, tax_rate=-1),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'tax_rate' for error in body['errors'])


def test_create_invoice_rejects_tax_rate_above_one_hundred(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id, tax_rate=100.01),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'tax_rate' for error in body['errors'])


def test_create_invoice_accepts_boundary_tax_rates(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    for tax_rate, expected_tax, expected_total in ((0, 0.0, 95.50), (100, 95.50, 191.00)):
        response = client.post(
            '/api/invoices',
            headers=auth_header(user_token),
            json=_valid_payload(customer.id, tax_rate=tax_rate),
        )
        assert response.status_code == 201
        created = response.get_json()['data']
        assert created['tax_rate'] == tax_rate
        assert created['tax_amount'] == expected_tax
        assert created['total'] == expected_total


def test_create_invoice_rejects_invalid_status(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id, status='shipped'),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'status' for error in body['errors'])


def test_create_invoice_rejects_invalid_date(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json=_valid_payload(customer.id, invoice_date='15/04/2026'),
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'invoice_date' for error in body['errors'])


def test_update_invoice_rejects_malformed_json(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-JSON')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers={**auth_header(user_token), 'Content-Type': 'application/json'},
        data='{bad json',
    )
    _assert_structured_400(response)


def test_update_invoice_rejects_invalid_status(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-STATUS')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'status': 'cancelled'},
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'status' for error in body['errors'])


def test_update_invoice_allows_status_and_notes_changes(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-OK')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'status': 'paid', 'notes': 'Paid in cash'},
    )
    assert response.status_code == 200

    detail = client.get(f'/api/invoices/{invoice.id}', headers=auth_header(user_token))
    body = detail.get_json()
    assert body['status'] == 'paid'
    assert body['notes'] == 'Paid in cash'


def test_update_invoice_rejects_empty_line_items(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-EMPTY')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'line_items': []},
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'line_items' for error in body['errors'])


def test_update_invoice_rejects_negative_quantity_and_price(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-NEG')

    quantity_response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'line_items': [{'product_name': 'Pads', 'quantity': -1, 'unit_price': 10}]},
    )
    _assert_structured_400(quantity_response)

    price_response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'line_items': [{'product_name': 'Pads', 'quantity': 1, 'unit_price': -5}]},
    )
    _assert_structured_400(price_response)


def test_update_invoice_rejects_out_of_range_tax_rate(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-TAX')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'tax_rate': 150},
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'tax_rate' for error in body['errors'])


def test_update_invoice_rejects_another_users_customer(
    client, regular_user, other_user, user_token
):
    owner_customer = create_customer_for_user(regular_user.id, 'Owner Customer')
    foreign_customer = create_customer_for_user(other_user.id, 'Foreign Customer')
    invoice = create_invoice_for_user(regular_user.id, owner_customer.id, 'INV-UPD-CUST')

    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'customer_id': foreign_customer.id},
    )
    assert response.status_code == 404
    assert response.get_json()['error'] == 'Customer not found'


def test_update_invoice_recalculates_totals_when_line_items_change(
    client, regular_user, user_token
):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-TOTALS')

    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={
            'tax_rate': 5,
            'line_items': [
                {'product_name': 'Rotor', 'quantity': 2, 'unit_price': 50},
            ],
        },
    )
    assert response.status_code == 200

    detail = client.get(f'/api/invoices/{invoice.id}', headers=auth_header(user_token))
    body = detail.get_json()
    assert body['subtotal'] == 100.0
    assert body['tax_rate'] == 5
    assert body['tax_amount'] == 5.0
    assert body['total'] == 105.0
    assert len(body['line_items']) == 1
    assert body['line_items'][0]['product_name'] == 'Rotor'


def test_update_invoice_rejects_invalid_date(client, regular_user, user_token):
    customer = create_customer_for_user(regular_user.id)
    invoice = create_invoice_for_user(regular_user.id, customer.id, 'INV-UPD-DATE')
    response = client.put(
        f'/api/invoices/{invoice.id}',
        headers=auth_header(user_token),
        json={'invoice_date': 'not-a-date'},
    )
    body = _assert_structured_400(response)
    assert any(error['field'] == 'invoice_date' for error in body['errors'])
