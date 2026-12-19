"""Authentication and signed JWT tests."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest

from auth import JWT_ALGORITHM, JWT_SECRET, create_token
from tests.conftest import auth_header, login


BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_login_issues_signed_jwt(client, admin_user):
    response = client.post('/api/auth/login', json={
        'email': admin_user.email,
        'password': 'adminpass',
    })

    assert response.status_code == 200
    payload = response.get_json()
    token = payload['token']

    assert token
    assert not token.startswith('simple_token_')
    assert token.count('.') == 2

    decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    assert decoded['user_id'] == admin_user.id
    assert 'exp' in decoded
    assert payload['user']['email'] == admin_user.email
    assert payload['user']['role'] == 'admin'


def test_login_rejects_invalid_credentials(client, admin_user):
    response = client.post('/api/auth/login', json={
        'email': admin_user.email,
        'password': 'wrong-password',
    })
    assert response.status_code == 401


def test_me_accepts_valid_bearer_token(client, admin_user, admin_token):
    response = client.get('/api/auth/me', headers=auth_header(admin_token))
    assert response.status_code == 200
    assert response.get_json()['user']['id'] == admin_user.id


def test_protected_route_rejects_missing_token(client):
    response = client.get('/api/auth/me')
    assert response.status_code == 401


@pytest.mark.parametrize('token', [
    'simple_token_1',
    'not-a-jwt',
    'abc.def',
    'Bearer',
    '',
])
def test_protected_route_rejects_malformed_or_forged_tokens(client, token):
    headers = {'Authorization': f'Bearer {token}'} if token != 'Bearer' else {'Authorization': 'Bearer'}
    if token == '':
        headers = {'Authorization': 'Bearer '}
    response = client.get('/api/dashboard/stats', headers=headers)
    assert response.status_code == 401


def test_protected_route_rejects_token_signed_with_wrong_secret(client, admin_user):
    forged = jwt.encode(
        {
            'user_id': admin_user.id,
            'exp': datetime.now(timezone.utc) + timedelta(days=1),
        },
        'wrong-secret-key',
        algorithm=JWT_ALGORITHM,
    )
    response = client.get('/api/auth/users', headers=auth_header(forged))
    assert response.status_code == 401


def test_protected_route_rejects_expired_token(client, admin_user):
    expired = jwt.encode(
        {
            'user_id': admin_user.id,
            'exp': datetime.now(timezone.utc) - timedelta(minutes=5),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response = client.get('/api/auth/me', headers=auth_header(expired))
    assert response.status_code == 401


def test_legacy_simple_token_cannot_impersonate_admin(client, admin_user):
    response = client.get(
        '/api/auth/users',
        headers=auth_header(f'simple_token_{admin_user.id}'),
    )
    assert response.status_code == 401

    stats = client.get(
        '/api/dashboard/stats',
        headers=auth_header(f'simple_token_{admin_user.id}'),
    )
    assert stats.status_code == 401


def test_create_token_round_trip(admin_user):
    token = create_token(admin_user.id)
    decoded = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    assert decoded['user_id'] == admin_user.id


def test_production_startup_fails_without_jwt_secret():
    env = os.environ.copy()
    env['FLASK_ENV'] = 'production'
    env.pop('JWT_SECRET_KEY', None)
    env.pop('JWT_SECRET', None)
    env.pop('SECRET_KEY', None)
    env['DATABASE_URL'] = 'sqlite:///:memory:'

    result = subprocess.run(
        [sys.executable, '-c', 'import auth'],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    combined = f'{result.stdout}\n{result.stderr}'
    assert 'must be set in production' in combined


def test_non_production_allows_dev_jwt_fallback():
    env = os.environ.copy()
    env['FLASK_ENV'] = 'development'
    env.pop('JWT_SECRET_KEY', None)
    env.pop('JWT_SECRET', None)
    env.pop('SECRET_KEY', None)
    env['DATABASE_URL'] = 'sqlite:///:memory:'

    result = subprocess.run(
        [sys.executable, '-c', 'import auth; print(auth.JWT_SECRET)'],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert 'dev-jwt-secret-change-in-production' in result.stdout
