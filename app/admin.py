"""Administración: tarifa vigente y usuarios del sistema. Solo rol admin."""
import re

import pymysql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from .auth import role_required
from .billing import BillingError, Tariff, calculate_charge, to_money
from .db import commit, execute, query, rollback

bp = Blueprint("admin", __name__, url_prefix="/admin")

USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,50}$")
ROLES = ("admin", "cajero")
MIN_PASSWORD = 8


@bp.before_request
@role_required("admin")
def admin_only():
    """Todas las rutas de este blueprint requieren rol admin."""
    return None


def validate_tariff(form):
    errors = []
    data = {}
    try:
        for key in ("base_fee", "extra_m3_price", "step_increase"):
            data[key] = to_money(form.get(key, "0") or "0")
        if min(data["base_fee"], data["extra_m3_price"], data["step_increase"]) < 0:
            errors.append("Los montos no pueden ser negativos.")
    except BillingError:
        errors.append("La cuota mínima y los precios deben ser números.")
    for key, label in (("base_m3", "Los m³ incluidos"), ("step_from_m3", "El m³ donde inicia el escalonado"),
                       ("step_m3", "El tamaño del escalón")):
        value = (form.get(key, "0") or "0").strip()
        if not value.isdigit():
            errors.append(f"{label} debe ser un número entero.")
        else:
            data[key] = int(value)
    return data, errors


def validate_new_user(form):
    data = {
        "username": form.get("username", "").strip().lower(),
        "full_name": form.get("full_name", "").strip(),
        "role": form.get("role", ""),
        "password": form.get("password", ""),
    }
    errors = []
    if not USERNAME_RE.match(data["username"]):
        errors.append("El usuario debe tener de 3 a 50 caracteres: letras minúsculas, números, _ o punto.")
    if not data["full_name"]:
        errors.append("El nombre es obligatorio.")
    if data["role"] not in ROLES:
        errors.append("Rol inválido.")
    errors.extend(password_errors(data["password"]))
    return data, errors


def password_errors(password):
    if len(password) < MIN_PASSWORD:
        return [f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres."]
    return []


# ---------- Tarifa ----------

@bp.route("/tariff", methods=["GET", "POST"])
def tariff():
    if request.method == "POST":
        data, errors = validate_tariff(request.form)
        if not errors:
            # No se edita la tarifa anterior: se agrega una nueva vigente desde hoy,
            # asi los cargos ya generados conservan la tarifa con la que se calcularon.
            execute(
                """INSERT INTO tariffs (base_fee, base_m3, extra_m3_price, step_from_m3,
                                       step_m3, step_increase, valid_from, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, CURDATE(), %s)""",
                (data["base_fee"], data["base_m3"], data["extra_m3_price"], data["step_from_m3"],
                 data["step_m3"], data["step_increase"], g.user["id"]),
            )
            commit()
            flash("Nueva tarifa guardada. Aplica a las lecturas que se capturen desde hoy.", "success")
            return redirect(url_for("admin.tariff"))
        for error in errors:
            flash(error, "error")

    history = query(
        """SELECT t.*, u.full_name AS created_by_name
           FROM tariffs t LEFT JOIN system_users u ON u.id = t.created_by
           ORDER BY t.valid_from DESC, t.id DESC"""
    )
    for row in history:
        row["description"] = Tariff.from_row(row).describe()
    current = history[0] if history else None
    examples = []
    if current:
        tariff_obj = Tariff.from_row(current)
        examples = [{"m3": m3, "amount": calculate_charge(m3, tariff_obj)}
                    for m3 in (8, 16, 24, 43, 74, 82)]
    return render_template("admin/tariff.html", current=current, history=history,
                           examples=examples)


# ---------- Usuarios del sistema ----------

@bp.route("/users")
def users():
    rows = query(
        """SELECT u.id, u.username, u.full_name, u.active, u.created_at, r.name AS role
           FROM system_users u JOIN roles r ON r.id = u.role_id ORDER BY u.username"""
    )
    return render_template("admin/users.html", users=rows, roles=ROLES, min_password=MIN_PASSWORD)


@bp.route("/users/new", methods=["POST"])
def new_user():
    data, errors = validate_new_user(request.form)
    if not errors:
        try:
            execute(
                """INSERT INTO system_users (username, full_name, password_hash, role_id)
                   SELECT %s, %s, %s, id FROM roles WHERE name = %s""",
                (data["username"], data["full_name"],
                 generate_password_hash(data["password"]), data["role"]),
            )
            commit()
            flash(f"Usuario {data['username']} creado.", "success")
        except pymysql.err.IntegrityError:
            rollback()
            errors.append("Ese nombre de usuario ya existe.")
    for error in errors:
        flash(error, "error")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
def toggle_user(user_id):
    if user_id == g.user["id"]:
        flash("No puedes desactivar tu propio usuario.", "error")
        return redirect(url_for("admin.users"))
    if query("SELECT id FROM system_users WHERE id = %s", (user_id,), one=True) is None:
        abort(404)
    execute("UPDATE system_users SET active = NOT active WHERE id = %s", (user_id,))
    commit()
    flash("Estado del usuario actualizado.", "info")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/password", methods=["POST"])
def reset_password(user_id):
    password = request.form.get("password", "")
    errors = password_errors(password)
    if not errors:
        execute("UPDATE system_users SET password_hash = %s WHERE id = %s",
                (generate_password_hash(password), user_id))
        commit()
        flash("Contraseña actualizada.", "success")
    for error in errors:
        flash(error, "error")
    return redirect(url_for("admin.users"))
