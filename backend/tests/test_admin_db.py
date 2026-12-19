"""Protection tests for seed, init, and database status endpoints."""
from tests.conftest import auth_header


SENSITIVE_DB_KEYS = {
    'user_count',
    'admin_exists',
    'flask_env',
    'tables_created',
    'error',
    'database_url',
    'DATABASE_URL',
}


def test_db_status_does_not_leak_sensitive_details(client):
    response = client.get('/api/db-status')
    assert response.status_code in (200, 503)
    payload = response.get_json()
    assert 'status' in payload
    leaked = SENSITIVE_DB_KEYS.intersection(payload.keys())
    assert not leaked, f'db-status leaked sensitive keys: {leaked}'
    serialized = str(payload).lower()
    assert 'admin@' not in serialized
    assert 'password' not in serialized
    assert 'sqlite' not in serialized
    assert 'postgres' not in serialized


def test_seed_db_requires_authentication(client):
    get_response = client.get('/api/seed-db')
    post_response = client.post('/api/seed-db')
    assert get_response.status_code == 401
    assert post_response.status_code == 401


def test_init_db_requires_authentication(client):
    response = client.post('/api/init-db')
    assert response.status_code == 401


def test_non_admin_cannot_seed_or_init_db(client, user_token):
    headers = auth_header(user_token)
    assert client.get('/api/seed-db', headers=headers).status_code == 403
    assert client.post('/api/seed-db', headers=headers).status_code == 403
    assert client.post('/api/init-db', headers=headers).status_code == 403


def test_admin_can_init_db(client, admin_token):
    response = client.post('/api/init-db', headers=auth_header(admin_token))
    assert response.status_code == 200
    assert 'message' in response.get_json()


def test_admin_can_seed_db(client, admin_token):
    response = client.post('/api/seed-db', headers=auth_header(admin_token))
    assert response.status_code == 200
    assert 'seeded' in response.get_json()['message'].lower()


def test_forged_token_cannot_seed_db(client, admin_user):
    response = client.post(
        '/api/seed-db',
        headers=auth_header(f'simple_token_{admin_user.id}'),
    )
    assert response.status_code == 401
