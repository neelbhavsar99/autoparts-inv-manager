"""
Authentication blueprint for Flask application.
Uses signed JWT bearer tokens for API authentication.
"""
from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user
from models import get_db, User
from functools import wraps
from datetime import datetime, timedelta, timezone
import os
import jwt

# Create auth blueprint
auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

JWT_ALGORITHM = 'HS256'
JWT_EXPIRY_DAYS = 7
DEV_JWT_SECRET = 'dev-jwt-secret-change-in-production'


def is_production_env():
    """Return True when the app is running in a production environment."""
    env = (
        os.environ.get('FLASK_ENV')
        or os.environ.get('ENVIRONMENT')
        or os.environ.get('ENV')
        or ''
    ).strip().lower()
    return env == 'production'


def resolve_jwt_secret():
    """
    Resolve the JWT signing secret.

    Production requires JWT_SECRET_KEY or SECRET_KEY and fails fast if neither
    is set. Non-production environments may use a clearly labeled dev fallback.
    """
    secret = (
        os.environ.get('JWT_SECRET_KEY')
        or os.environ.get('JWT_SECRET')
        or os.environ.get('SECRET_KEY')
    )
    if secret:
        return secret

    if is_production_env():
        raise RuntimeError(
            'JWT_SECRET_KEY or SECRET_KEY environment variable must be set in production!'
        )

    print(
        'WARNING: JWT_SECRET_KEY/SECRET_KEY is not set; '
        'using an insecure development fallback. Do not use this in production.'
    )
    return DEV_JWT_SECRET


JWT_SECRET = resolve_jwt_secret()
JWT_ENABLED = True


def create_token(user_id):
    """Create a signed JWT that expires in 7 days."""
    now = datetime.now(timezone.utc)
    payload = {
        'user_id': int(user_id),
        'iat': now,
        'exp': now + timedelta(days=JWT_EXPIRY_DAYS),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    if isinstance(token, bytes):
        token = token.decode('utf-8')
    return token


def verify_token(token):
    """Verify a signed JWT and return user_id if valid, otherwise None."""
    if not token or not isinstance(token, str):
        return None

    # Reject legacy forgeable tokens and other unsigned values.
    if token.startswith('simple_token_'):
        return None

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={'require': ['exp', 'user_id']},
        )
        user_id = payload.get('user_id')
        if user_id is None:
            return None
        return int(user_id)
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, TypeError, ValueError):
        return None


def _extract_bearer_token():
    """Read a bearer token from the Authorization header."""
    header = request.headers.get('Authorization', '')
    if not header:
        return None
    if header.startswith('Bearer '):
        token = header[7:].strip()
        return token or None
    return header.strip() or None


def token_required(f):
    """Decorator to require a valid signed JWT in the Authorization header."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            return jsonify({'error': 'Token missing'}), 401

        user_id = verify_token(token)
        if not user_id:
            return jsonify({'error': 'Invalid token'}), 401

        db = get_db()
        try:
            user = db.query(User).get(user_id)
            if not user:
                return jsonify({'error': 'User not found'}), 401
            # Detach a usable identity for the request after the session closes.
            db.expunge(user)
        finally:
            db.close()

        return f(user, *args, **kwargs)
    return decorated


def admin_required(f):
    """Decorator to require admin role. Must be applied after token_required."""
    @wraps(f)
    def decorated(user, *args, **kwargs):
        if not user or getattr(user, 'role', None) != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(user, *args, **kwargs)
    return decorated


@auth_bp.route('/login', methods=['POST'])
def login():
    """User login endpoint"""
    data = request.get_json(silent=True) or {}
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({'error': 'Email and password required'}), 400

    db = get_db()
    try:
        user = db.query(User).filter_by(email=email).first()

        if not user or not user.check_password(password):
            return jsonify({'error': 'Invalid credentials'}), 401

        # Keep Flask-Login session for any remaining cookie-based flows.
        login_user(user, remember=True)

        token = create_token(user.id)

        return jsonify({
            'token': token,
            'user': {
                'id': user.id,
                'email': user.email,
                'name': user.name,
                'role': user.role
            }
        }), 200
    finally:
        db.close()


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """User logout endpoint. JWT auth is stateless; the client discards the token."""
    logout_user()
    return jsonify({'message': 'Logged out successfully'}), 200


@auth_bp.route('/me', methods=['GET'])
@token_required
def get_user(user):
    """Get current user info"""
    return jsonify({
        'user': {
            'id': user.id,
            'email': user.email,
            'name': user.name,
            'role': user.role
        }
    }), 200


@auth_bp.route('/users', methods=['GET'])
@token_required
@admin_required
def get_users(user):
    """Get all users (admin only)"""
    db = get_db()
    try:
        users = db.query(User).all()
        return jsonify([{
            'id': u.id,
            'email': u.email,
            'name': u.name,
            'role': u.role,
            'created_at': u.created_at.isoformat() if u.created_at else None
        } for u in users]), 200
    finally:
        db.close()


@auth_bp.route('/users', methods=['POST'])
@token_required
@admin_required
def create_user(user):
    """Create new user (admin only)"""
    data = request.get_json(silent=True) or {}
    email = data.get('email')
    password = data.get('password')
    name = data.get('name')
    role = data.get('role', 'user')

    if not all([email, password, name]):
        return jsonify({'error': 'Email, password, and name required'}), 400

    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400

    if role not in ['admin', 'user']:
        return jsonify({'error': 'Invalid role'}), 400

    db = get_db()
    try:
        if db.query(User).filter_by(email=email).first():
            return jsonify({'error': 'User already exists'}), 409

        new_user = User(
            email=email,
            name=name,
            role=role
        )
        new_user.set_password(password)

        db.add(new_user)
        db.commit()

        return jsonify({
            'id': new_user.id,
            'email': new_user.email,
            'name': new_user.name,
            'role': new_user.role
        }), 201
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@auth_bp.route('/users/<int:user_id>', methods=['PUT'])
@token_required
def update_user(user, user_id):
    """Update user (admin only or self)"""
    if user.role != 'admin' and user.id != user_id:
        return jsonify({'error': 'Unauthorized'}), 403

    data = request.get_json(silent=True) or {}
    db = get_db()

    try:
        target_user = db.query(User).get(user_id)
        if not target_user:
            return jsonify({'error': 'User not found'}), 404

        if 'name' in data:
            target_user.name = data['name']

        if 'email' in data:
            existing = db.query(User).filter_by(email=data['email']).first()
            if existing and existing.id != user_id:
                return jsonify({'error': 'Email already in use'}), 409
            target_user.email = data['email']

        if 'password' in data:
            if len(data['password']) < 8:
                return jsonify({'error': 'Password must be at least 8 characters'}), 400
            target_user.set_password(data['password'])

        if 'role' in data and user.role == 'admin':
            if data['role'] not in ['admin', 'user']:
                return jsonify({'error': 'Invalid role'}), 400
            target_user.role = data['role']

        db.commit()

        return jsonify({
            'id': target_user.id,
            'email': target_user.email,
            'name': target_user.name,
            'role': target_user.role
        }), 200
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()


@auth_bp.route('/users/<int:user_id>', methods=['DELETE'])
@token_required
@admin_required
def delete_user(user, user_id):
    """Delete user (admin only). Admins cannot delete their own account."""
    if user.id == user_id:
        return jsonify({'error': 'Cannot delete yourself'}), 400

    db = get_db()
    try:
        target_user = db.query(User).get(user_id)
        if not target_user:
            return jsonify({'error': 'User not found'}), 404

        db.delete(target_user)
        db.commit()

        return jsonify({'message': 'User deleted successfully'}), 200
    except Exception as e:
        db.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        db.close()
