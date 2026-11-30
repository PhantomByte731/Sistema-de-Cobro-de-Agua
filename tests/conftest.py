"""Fixtures compartidas. Las pruebas no necesitan MySQL: la consulta de
usuarios se reemplaza por una version en memoria."""
import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.auth import role_required

# Iteraciones bajas solo para que las pruebas sean rapidas
FAST_HASH = "pbkdf2:sha256:1000"

TEST_USERS = [
    {"id": 1, "username": "admin", "full_name": "Admin Prueba", "role": "admin",
     "password_hash": generate_password_hash("clave-admin", method=FAST_HASH)},
    {"id": 2, "username": "cajero", "full_name": "Cajero Prueba", "role": "cajero",
     "password_hash": generate_password_hash("clave-cajero", method=FAST_HASH)},
]


def fake_user_query(_sql, params=(), one=False):
    key = params[0]
    for user in TEST_USERS:
        if key in (user["id"], user["username"]):
            return dict(user)
    return None


def build_app(monkeypatch, csrf=False):
    monkeypatch.setattr("app.auth.query", fake_user_query)
    application = create_app({"TESTING": True, "SECRET_KEY": "test", "CSRF_ENABLED": csrf})

    @application.route("/solo-admin")
    @role_required("admin")
    def admin_only():
        return "ok admin"

    return application


@pytest.fixture
def app(monkeypatch):
    return build_app(monkeypatch)


@pytest.fixture
def client(app):
    return app.test_client()


def login_as(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
