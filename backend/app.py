"""
Flask application entry point
Optimized for low-resource environments (old MacBook Pro)
"""
import os
from flask import Flask, jsonify
from flask_login import LoginManager
from flask_cors import CORS
from sqlalchemy import text
from models import init_db, get_db, User
from auth import token_required, admin_required, is_production_env, resolve_jwt_secret

# Initialize Flask app
app = Flask(__name__)

# Security configuration
_secret_key = os.environ.get('SECRET_KEY') or os.environ.get('JWT_SECRET_KEY')
if is_production_env():
    app.config['DEBUG'] = False
    if not _secret_key:
        raise RuntimeError('SECRET_KEY or JWT_SECRET_KEY environment variable must be set in production!')
    # Fail fast if JWT signing secret cannot be resolved.
    resolve_jwt_secret()
    app.config['SECRET_KEY'] = _secret_key
else:
    app.config['SECRET_KEY'] = _secret_key or 'dev-secret-key-change-in-production'

app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = is_production_env()  # HTTPS only in production
app.config['SESSION_COOKIE_SAMESITE'] = 'None' if is_production_env() else 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours

# Enable CORS for frontend
allowed_origins = os.environ.get('CORS_ORIGINS', 'http://localhost:5173').split(',')
CORS(app,
     supports_credentials=True,
     origins=allowed_origins,
     allow_headers=['Content-Type', 'Authorization'],
     expose_headers=['Content-Type'],
     methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])

# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'


@login_manager.user_loader
def load_user(user_id):
    """Load user by ID for Flask-Login"""
    db = get_db()
    try:
        return db.query(User).get(int(user_id))
    finally:
        db.close()


@login_manager.unauthorized_handler
def unauthorized():
    """Return JSON 401 for API clients instead of redirecting to a login page."""
    return jsonify({'error': 'Authentication required'}), 401


# Register blueprints
from auth import auth_bp
from api.business import business_bp
from api.customers import customers_bp
from api.invoices import invoices_bp
from api.dashboard import dashboard_bp

app.register_blueprint(auth_bp, url_prefix='/api/auth')
app.register_blueprint(business_bp, url_prefix='/api/business')
app.register_blueprint(customers_bp, url_prefix='/api/customers')
app.register_blueprint(invoices_bp, url_prefix='/api/invoices')
app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')

# Ensure tables exist on startup so locked-down init endpoints are not required publicly.
init_db()


# Health check endpoint
@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'service': 'flask-backend'}), 200


# Database status endpoint — public callers receive only a generic status.
@app.route('/api/db-status', methods=['GET'])
def db_status():
    """Return a generic database availability status without leaking internals."""
    db = get_db()
    try:
        db.execute(text('SELECT 1'))
        return jsonify({'status': 'ok'}), 200
    except Exception:
        return jsonify({'status': 'unavailable'}), 503
    finally:
        db.close()


@app.route('/api/seed-db', methods=['POST', 'GET'])
@token_required
@admin_required
def manual_seed(user):
    """Manually seed the database (admin only)."""
    try:
        init_db()
        from seed import seed_database
        seed_database()
        return jsonify({'message': 'Database seeded successfully'}), 200
    except Exception:
        return jsonify({'error': 'Failed to seed database'}), 500


@app.route('/api/init-db', methods=['POST'])
@token_required
@admin_required
def initialize_database(user):
    """Initialize database tables (admin only)."""
    try:
        init_db()
        return jsonify({'message': 'Database tables created successfully'}), 200
    except Exception:
        return jsonify({'error': 'Failed to initialize database'}), 500


# Error handlers
@app.errorhandler(400)
def bad_request(error):
    return jsonify({
        'error': 'Missing or malformed JSON payload',
        'errors': [{'field': 'body', 'message': 'Request body must be valid JSON'}],
    }), 400


@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500


if __name__ == '__main__':
    # Auto-seed in production if database is empty
    if is_production_env():
        db = get_db()
        try:
            if db.query(User).count() == 0:
                print("Empty database detected, running seed...")
                from seed import seed_database
                seed_database()
        finally:
            db.close()

    print("Database initialized")
    print("Starting Flask server on http://localhost:5000")

    app.run(
        host='0.0.0.0',
        port=5000,
        debug=not is_production_env(),
        threaded=True,
        use_reloader=True
    )
