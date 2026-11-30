"""Padron: titulares del servicio y sus tomas de agua.

El cajero puede consultar; solo el administrador da de alta, edita o suspende.
"""
import re

import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import role_required
from .billing import unpaid_periods
from .db import commit, execute, query, rollback

bp = Blueprint("customers", __name__)

PHONE_RE = re.compile(r"^[0-9 +\-]{7,20}$")


def validate_customer(form):
    data = {
        "full_name": form.get("full_name", "").strip(),
        "phone": form.get("phone", "").strip() or None,
    }
    errors = []
    if not data["full_name"]:
        errors.append("El nombre es obligatorio.")
    elif len(data["full_name"]) > 120:
        errors.append("El nombre no debe pasar de 120 caracteres.")
    if data["phone"] and not PHONE_RE.match(data["phone"]):
        errors.append("El telefono solo puede tener numeros, espacios, + y guiones (7 a 20).")
    return data, errors


def validate_connection(form):
    data = {
        "connection_number": form.get("connection_number", "").strip().upper(),
        "meter_number": form.get("meter_number", "").strip().upper(),
        "initial_reading": form.get("initial_reading", "0").strip() or "0",
    }
    errors = []
    if not data["connection_number"]:
        errors.append("El numero de toma es obligatorio.")
    if not data["meter_number"]:
        errors.append("El numero de medidor es obligatorio.")
    if not data["initial_reading"].isdigit():
        errors.append("La lectura inicial debe ser un numero entero mayor o igual a 0.")
    else:
        data["initial_reading"] = int(data["initial_reading"])
    return data, errors


def get_customer_or_404(customer_id):
    customer = query("SELECT * FROM customers WHERE id = %s", (customer_id,), one=True)
    if customer is None:
        abort(404)
    return customer


# ---------- Titulares ----------

@bp.route("/customers")
def list_customers():
    search = request.args.get("q", "").strip()
    sql = """
        SELECT cu.id, cu.full_name, cu.phone, cu.active,
               COUNT(c.id) AS connections,
               COALESCE(SUM(b.balance), 0) AS balance
        FROM customers cu
        LEFT JOIN connections c ON c.customer_id = cu.id
        LEFT JOIN connection_balances b ON b.connection_id = c.id
        {where}
        GROUP BY cu.id, cu.full_name, cu.phone, cu.active
        ORDER BY cu.full_name
    """
    if search:
        like = f"%{search}%"
        rows = query(sql.format(where="""WHERE cu.full_name LIKE %s
                     OR c.connection_number LIKE %s OR c.meter_number LIKE %s"""),
                     (like, like, like))
    else:
        rows = query(sql.format(where=""))
    return render_template("customers/list.html", customers=rows, search=search)


@bp.route("/customers/new", methods=["GET", "POST"])
@role_required("admin")
def new_customer():
    data = {"full_name": "", "phone": ""}
    if request.method == "POST":
        data, errors = validate_customer(request.form)
        if not errors:
            new_id = execute("INSERT INTO customers (full_name, phone) VALUES (%s, %s)",
                             (data["full_name"], data["phone"]))
            commit()
            flash("Titular registrado. Ahora agrega su toma de agua.", "success")
            return redirect(url_for("customers.new_connection", customer_id=new_id))
        for error in errors:
            flash(error, "error")
    return render_template("customers/form.html", customer=data, title="Nuevo titular")


@bp.route("/customers/<int:customer_id>")
def customer_detail(customer_id):
    customer = get_customer_or_404(customer_id)
    connections = query(
        """SELECT c.*, b.balance
           FROM connections c JOIN connection_balances b ON b.connection_id = c.id
           WHERE c.customer_id = %s ORDER BY c.connection_number""",
        (customer_id,),
    )
    return render_template("customers/detail.html", customer=customer, connections=connections)


@bp.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_customer(customer_id):
    customer = get_customer_or_404(customer_id)
    if request.method == "POST":
        data, errors = validate_customer(request.form)
        if not errors:
            execute("UPDATE customers SET full_name = %s, phone = %s WHERE id = %s",
                    (data["full_name"], data["phone"], customer_id))
            commit()
            flash("Datos actualizados.", "success")
            return redirect(url_for("customers.customer_detail", customer_id=customer_id))
        for error in errors:
            flash(error, "error")
        customer.update(data)
    return render_template("customers/form.html", customer=customer, title="Editar titular")


@bp.route("/customers/<int:customer_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_customer(customer_id):
    customer = get_customer_or_404(customer_id)
    # Baja logica: no se borra para conservar el historial de cobros
    execute("UPDATE customers SET active = NOT active WHERE id = %s", (customer_id,))
    commit()
    flash("Titular dado de baja." if customer["active"] else "Titular reactivado.", "info")
    return redirect(url_for("customers.customer_detail", customer_id=customer_id))


# ---------- Tomas de agua ----------

@bp.route("/customers/<int:customer_id>/connections/new", methods=["GET", "POST"])
@role_required("admin")
def new_connection(customer_id):
    customer = get_customer_or_404(customer_id)
    data = {"connection_number": "", "meter_number": "", "initial_reading": 0}
    if request.method == "POST":
        data, errors = validate_connection(request.form)
        if not errors:
            try:
                new_id = execute(
                    """INSERT INTO connections
                       (customer_id, connection_number, meter_number, initial_reading)
                       VALUES (%s, %s, %s, %s)""",
                    (customer_id, data["connection_number"], data["meter_number"],
                     data["initial_reading"]),
                )
                commit()
                flash("Toma registrada.", "success")
                return redirect(url_for("customers.connection_detail", connection_id=new_id))
            except pymysql.err.IntegrityError:
                rollback()
                errors.append("Ya existe una toma con ese numero o ese medidor.")
        for error in errors:
            flash(error, "error")
    return render_template("connections/form.html", customer=customer, connection=data)


def get_connection_or_404(connection_id):
    connection = query(
        """SELECT c.*, cu.full_name, cu.phone, b.total_charged, b.total_paid, b.balance
           FROM connections c
           JOIN customers cu ON cu.id = c.customer_id
           JOIN connection_balances b ON b.connection_id = c.id
           WHERE c.id = %s""",
        (connection_id,), one=True,
    )
    if connection is None:
        abort(404)
    return connection


@bp.route("/connections/<int:connection_id>")
def connection_detail(connection_id):
    connection = get_connection_or_404(connection_id)
    charges = query(
        """SELECT ch.period, r.value_m3, ch.consumption_m3, ch.amount
           FROM charges ch JOIN readings r ON r.id = ch.reading_id
           WHERE ch.connection_id = %s ORDER BY ch.period DESC""",
        (connection_id,),
    )
    payments = query(
        """SELECT p.id, p.amount, p.paid_at, u.full_name AS received_by
           FROM payments p JOIN system_users u ON u.id = p.received_by
           WHERE p.connection_id = %s ORDER BY p.paid_at DESC""",
        (connection_id,),
    )
    pending = unpaid_periods([(c["period"], c["amount"]) for c in charges],
                             connection["total_paid"])
    return render_template("connections/detail.html", connection=connection,
                           charges=charges, payments=payments, pending=pending)


@bp.route("/connections/<int:connection_id>/status", methods=["POST"])
@role_required("admin")
def toggle_connection(connection_id):
    connection = get_connection_or_404(connection_id)
    new_status = "suspendida" if connection["status"] == "activa" else "activa"
    execute("UPDATE connections SET status = %s WHERE id = %s", (new_status, connection_id))
    commit()
    flash(f"Toma {connection['connection_number']} {new_status}.", "info")
    return redirect(url_for("customers.connection_detail", connection_id=connection_id))
