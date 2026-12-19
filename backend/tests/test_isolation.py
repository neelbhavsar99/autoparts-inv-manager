"""Per-user data isolation tests."""
from tests.conftest import (
    auth_header,
    create_business_for_user,
    create_customer_for_user,
    create_invoice_for_user,
)


def test_users_cannot_list_each_others_customers(client, regular_user, other_user, user_token, other_token):
    own_customer = create_customer_for_user(regular_user.id, 'Owner Customer')
    create_customer_for_user(other_user.id, 'Other Customer')

    owner_list = client.get('/api/customers', headers=auth_header(user_token))
    other_list = client.get('/api/customers', headers=auth_header(other_token))

    assert owner_list.status_code == 200
    assert other_list.status_code == 200

    owner_ids = {customer['id'] for customer in owner_list.get_json()}
    other_ids = {customer['id'] for customer in other_list.get_json()}

    assert own_customer.id in owner_ids
    assert own_customer.id not in other_ids
    assert owner_ids.isdisjoint(other_ids)


def test_users_cannot_read_or_mutate_each_others_invoices(
    client, regular_user, other_user, user_token, other_token
):
    owner_customer = create_customer_for_user(regular_user.id, 'Invoice Owner')
    other_customer = create_customer_for_user(other_user.id, 'Invoice Other')
    owner_invoice = create_invoice_for_user(regular_user.id, owner_customer.id, 'INV-OWNER-1')
    other_invoice = create_invoice_for_user(other_user.id, other_customer.id, 'INV-OTHER-1')

    owner_list = client.get('/api/invoices', headers=auth_header(user_token))
    assert owner_list.status_code == 200
    owner_invoice_ids = {invoice['id'] for invoice in owner_list.get_json()['data']}
    assert owner_invoice.id in owner_invoice_ids
    assert other_invoice.id not in owner_invoice_ids

    forbidden_get = client.get(
        f'/api/invoices/{other_invoice.id}',
        headers=auth_header(user_token),
    )
    assert forbidden_get.status_code == 404

    forbidden_update = client.put(
        f'/api/invoices/{other_invoice.id}',
        headers=auth_header(user_token),
        json={'notes': 'hijacked'},
    )
    assert forbidden_update.status_code == 404

    forbidden_delete = client.delete(
        f'/api/invoices/{other_invoice.id}',
        headers=auth_header(user_token),
    )
    assert forbidden_delete.status_code == 404

    still_there = client.get(
        f'/api/invoices/{other_invoice.id}',
        headers=auth_header(other_token),
    )
    assert still_there.status_code == 200


def test_users_cannot_create_invoice_for_another_users_customer(
    client, other_user, user_token
):
    foreign_customer = create_customer_for_user(other_user.id, 'Foreign Customer')
    response = client.post(
        '/api/invoices',
        headers=auth_header(user_token),
        json={
            'customer_id': foreign_customer.id,
            'line_items': [{
                'product_name': 'Oil Filter',
                'quantity': 1,
                'unit_price': 25,
            }],
        },
    )
    assert response.status_code == 404


def test_dashboard_stats_are_scoped_to_authenticated_user(
    client, regular_user, other_user, user_token, other_token
):
    owner_customer = create_customer_for_user(regular_user.id, 'Dash Owner')
    other_customer = create_customer_for_user(other_user.id, 'Dash Other')
    create_invoice_for_user(regular_user.id, owner_customer.id, 'INV-DASH-OWNER', total=200.0)
    create_invoice_for_user(other_user.id, other_customer.id, 'INV-DASH-OTHER', total=900.0)

    owner_stats = client.get('/api/dashboard/stats', headers=auth_header(user_token))
    other_stats = client.get('/api/dashboard/stats', headers=auth_header(other_token))

    assert owner_stats.status_code == 200
    assert other_stats.status_code == 200

    owner_products = {row['product'] for row in owner_stats.get_json()['top_products']}
    other_products = {row['product'] for row in other_stats.get_json()['top_products']}
    # Both invoices use the same line-item description, so isolation is asserted
    # through monthly totals rather than product names.
    owner_month_total = sum(row['total'] for row in owner_stats.get_json()['monthly_sales'])
    other_month_total = sum(row['total'] for row in other_stats.get_json()['monthly_sales'])

    assert owner_month_total == 200.0
    assert other_month_total == 900.0
    assert owner_products == other_products == {'Brake Pads'}


def test_business_settings_are_isolated(client, regular_user, other_user, user_token, other_token):
    create_business_for_user(regular_user.id)
    missing = client.get('/api/business', headers=auth_header(other_token))
    assert missing.status_code == 404

    owner = client.get('/api/business', headers=auth_header(user_token))
    assert owner.status_code == 200
    assert owner.get_json()['company_name'] == 'Test Auto Parts'


def test_invoice_endpoints_require_jwt(client):
    assert client.get('/api/invoices').status_code == 401
    assert client.get('/api/customers').status_code == 401
    assert client.get('/api/dashboard/stats').status_code == 401
    assert client.get('/api/business').status_code == 401
