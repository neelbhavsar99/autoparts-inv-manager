"""Shared pytest fixtures for backend API tests."""
import os
import tempfile

import pytest

# Configure an isolated SQLite database and secrets before importing the app.
_DB_FD, _DB_PATH = tempfile.mkstemp(suffix='.db')
os.close(_DB_FD)
os.environ['DATABASE_URL'] = f'sqlite:///{_DB_PATH}'
os.environ['FLASK_ENV'] = 'testing'
os.environ['JWT_SECRET_KEY'] = 'test-jwt-secret-key-for-pytest-suite'
os.environ['SECRET_KEY'] = 'test-flask-secret-key-for-pytest-suite'
os.environ.pop('ENVIRONMENT', None)

from app import app as flask_app  # noqa: E402
from models import (  # noqa: E402
    Base,
    BusinessInfo,
    Customer,
    Invoice,
    InvoiceLineItem,
    SessionLocal,
    User,
    engine,
    get_db,
    init_db,
)


def _reset_database():
    SessionLocal.remove()
    Base.metadata.drop_all(bind=engine)
    init_db()


@pytest.fixture(scope='session', autouse=True)
def _cleanup_temp_db():
    yield
    SessionLocal.remove()
    engine.dispose()
    try:
        os.remove(_DB_PATH)
    except OSError:
        pass


@pytest.fixture
def app():
    flask_app.config['TESTING'] = True
    _reset_database()
    yield flask_app
    SessionLocal.remove()


@pytest.fixture
def client(app):
    return app.test_client()


def create_user(email, password, name, role='user'):
    db = get_db()
    try:
        user = User(email=email, name=name, role=role)
        user.set_password(password)
        db.add(user)
        db.commit()
        db.refresh(user)
        db.expunge(user)
        return user
    finally:
        db.close()


def auth_header(token):
    return {'Authorization': f'Bearer {token}'}


def login(client, email, password):
    response = client.post('/api/auth/login', json={'email': email, 'password': password})
    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    return payload['token'], payload['user']


@pytest.fixture
def admin_user(app):
    return create_user('admin@example.com', 'adminpass', 'Admin User', role='admin')


@pytest.fixture
def regular_user(app):
    return create_user('user@example.com', 'userpass1', 'Regular User', role='user')


@pytest.fixture
def other_user(app):
    return create_user('other@example.com', 'otherpass', 'Other User', role='user')


@pytest.fixture
def admin_token(client, admin_user):
    token, _ = login(client, admin_user.email, 'adminpass')
    return token


@pytest.fixture
def user_token(client, regular_user):
    token, _ = login(client, regular_user.email, 'userpass1')
    return token


@pytest.fixture
def other_token(client, other_user):
    token, _ = login(client, other_user.email, 'otherpass')
    return token


def create_customer_for_user(user_id, name='Acme Customer'):
    db = get_db()
    try:
        customer = Customer(
            user_id=user_id,
            name=name,
            address='123 Main St',
            phone='555-0100',
            email=f'{name.replace(" ", "").lower()}@example.com',
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
        db.expunge(customer)
        return customer
    finally:
        db.close()


def create_invoice_for_user(user_id, customer_id, invoice_number, total=113.0):
    db = get_db()
    try:
        invoice = Invoice(
            user_id=user_id,
            customer_id=customer_id,
            invoice_number=invoice_number,
            subtotal=100.0,
            tax_percent=13.0,
            tax_amount=13.0,
            total=total,
            status='pending',
        )
        db.add(invoice)
        db.flush()
        db.add(InvoiceLineItem(
            invoice_id=invoice.id,
            description='Brake Pads',
            quantity=1,
            unit_price=100.0,
            total=100.0,
        ))
        db.commit()
        db.refresh(invoice)
        db.expunge(invoice)
        return invoice
    finally:
        db.close()


def create_business_for_user(user_id):
    db = get_db()
    try:
        business = BusinessInfo(
            user_id=user_id,
            company_name='Test Auto Parts',
            address='1 Shop Road',
            phone='555-0199',
            email='shop@example.com',
        )
        db.add(business)
        db.commit()
        db.refresh(business)
        db.expunge(business)
        return business
    finally:
        db.close()
