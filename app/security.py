"""Proteccion CSRF sencilla para formularios HTML.

Cada sesion recibe un token aleatorio. Todo POST debe enviarlo en el campo
oculto `csrf_token`; si falta o no coincide, la peticion se rechaza con 400.
"""
import hmac
import secrets

from flask import abort, request, session


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def init_app(app):
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if not app.config.get("CSRF_ENABLED", True) or request.method != "POST":
            return None
        sent = request.form.get("csrf_token", "")
        expected = session.get("_csrf", "")
        if not sent or not hmac.compare_digest(sent, expected):
            abort(400)
        return None
