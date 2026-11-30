"""Inicio de sesión y control de acceso por rol.

Todas las paginas requieren sesión por defecto (excepto login y archivos
estaticos). Las acciones de administrador se protegen con @role_required.
"""
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash

from .db import query

bp = Blueprint("auth", __name__)

PUBLIC_ENDPOINTS = {"auth.login", "static"}

USER_SQL = """
    SELECT u.id, u.username, u.full_name, u.password_hash, r.name AS role
    FROM system_users u
    JOIN roles r ON r.id = u.role_id
    WHERE {where} AND u.active = TRUE
"""


@bp.before_app_request
def load_user_and_require_login():
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.user = query(USER_SQL.format(where="u.id = %s"), (user_id,), one=True)
        if g.user is None:  # usuario desactivado o eliminado
            session.clear()
        else:
            g.user.pop("password_hash", None)  # no se necesita fuera del login

    if g.user is None and request.endpoint not in PUBLIC_ENDPOINTS:
        return redirect(url_for("auth.login"))
    return None


def role_required(*roles):
    """Restringe una vista a uno o varios roles. Responde 403 si no coincide."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None or g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = query(USER_SQL.format(where="u.username = %s"), (username,), one=True)

        if user and check_password_hash(user["password_hash"], password):
            session.clear()  # evita fijación de sesión
            session["user_id"] = user["id"]
            return redirect(url_for("main.dashboard"))

        # Mensaje genérico: no revela si el usuario existe
        flash("Usuario o contraseña incorrectos.", "error")

    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Sesión cerrada.", "info")
    return redirect(url_for("auth.login"))
