"""Admin RBAC tests for user management endpoints."""
from tests.conftest import auth_header, create_user


def test_non_admin_cannot_list_users(client, user_token):
    response = client.get('/api/auth/users', headers=auth_header(user_token))
    assert response.status_code == 403
    assert response.get_json()['error'] == 'Admin access required'


def test_non_admin_cannot_create_users(client, user_token):
    response = client.post(
        '/api/auth/users',
        headers=auth_header(user_token),
        json={
            'email': 'newbie@example.com',
            'name': 'New User',
            'password': 'password1',
            'role': 'user',
        },
    )
    assert response.status_code == 403


def test_non_admin_cannot_delete_users(client, user_token, admin_user):
    response = client.delete(
        f'/api/auth/users/{admin_user.id}',
        headers=auth_header(user_token),
    )
    assert response.status_code == 403


def test_unauthenticated_user_management_is_rejected(client, admin_user):
    assert client.get('/api/auth/users').status_code == 401
    assert client.post('/api/auth/users', json={
        'email': 'x@example.com',
        'name': 'X',
        'password': 'password1',
    }).status_code == 401
    assert client.delete(f'/api/auth/users/{admin_user.id}').status_code == 401


def test_admin_can_list_create_and_delete_users(client, admin_token, admin_user):
    list_response = client.get('/api/auth/users', headers=auth_header(admin_token))
    assert list_response.status_code == 200
    emails = {user['email'] for user in list_response.get_json()}
    assert admin_user.email in emails

    create_response = client.post(
        '/api/auth/users',
        headers=auth_header(admin_token),
        json={
            'email': 'staff@example.com',
            'name': 'Staff User',
            'password': 'password1',
            'role': 'user',
        },
    )
    assert create_response.status_code == 201
    created_id = create_response.get_json()['id']

    delete_response = client.delete(
        f'/api/auth/users/{created_id}',
        headers=auth_header(admin_token),
    )
    assert delete_response.status_code == 200

    remaining = client.get('/api/auth/users', headers=auth_header(admin_token)).get_json()
    remaining_ids = {user['id'] for user in remaining}
    assert created_id not in remaining_ids


def test_admin_cannot_delete_self(client, admin_token, admin_user):
    response = client.delete(
        f'/api/auth/users/{admin_user.id}',
        headers=auth_header(admin_token),
    )
    assert response.status_code == 400
    assert 'yourself' in response.get_json()['error'].lower()


def test_delete_user_requires_jwt_not_session_cookie_alone(client, admin_user):
    victim = create_user('victim@example.com', 'victimpass', 'Victim User', role='user')

    login_response = client.post('/api/auth/login', json={
        'email': admin_user.email,
        'password': 'adminpass',
    })
    assert login_response.status_code == 200

    # Session cookie from login is present on the client, but no bearer token is sent.
    response = client.delete(f'/api/auth/users/{victim.id}')
    assert response.status_code == 401
