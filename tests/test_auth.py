from conftest import build_app, login_as


def test_pages_require_login(client):
    resp = client.get("/solo-admin")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_login_page_is_public(client):
    assert client.get("/login").status_code == 200


def test_login_with_wrong_password_fails(client):
    resp = client.post("/login", data={"username": "admin", "password": "incorrecta"})
    assert resp.status_code == 200
    assert "incorrectos" in resp.get_data(as_text=True)
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_with_unknown_user_shows_same_message(client):
    resp = client.post("/login", data={"username": "nadie", "password": "x"})
    assert "Usuario o contraseña incorrectos" in resp.get_data(as_text=True)


def test_login_success_creates_session(client):
    resp = client.post("/login", data={"username": "cajero", "password": "clave-cajero"})
    assert resp.status_code == 302
    with client.session_transaction() as sess:
        assert sess["user_id"] == 2


def test_cashier_cannot_open_admin_page(client):
    login_as(client, 2)
    assert client.get("/solo-admin").status_code == 403


def test_admin_can_open_admin_page(client):
    login_as(client, 1)
    resp = client.get("/solo-admin")
    assert resp.status_code == 200
    assert resp.get_data(as_text=True) == "ok admin"


def test_logout_clears_session(client):
    login_as(client, 1)
    client.post("/logout")
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_post_without_csrf_token_is_rejected(monkeypatch):
    client = build_app(monkeypatch, csrf=True).test_client()
    resp = client.post("/login", data={"username": "admin", "password": "clave-admin"})
    assert resp.status_code == 400


def test_post_with_csrf_token_is_accepted(monkeypatch):
    client = build_app(monkeypatch, csrf=True).test_client()
    client.get("/login")  # genera el token en la sesion
    with client.session_transaction() as sess:
        token = sess["_csrf"]
    resp = client.post("/login", data={"username": "admin", "password": "clave-admin",
                                       "csrf_token": token})
    assert resp.status_code == 302
