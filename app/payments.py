"""Registro de pagos (totales o parciales) y recibo imprimible."""
from datetime import date

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from .billing import BillingError, unpaid_periods, validate_payment
from .db import commit, execute, query, rollback

bp = Blueprint("payments", __name__)


def connection_with_balance(connection_id, lock=False):
    """Toma con su saldo. Con lock=True bloquea la fila hasta el commit para que
    dos cajeros no cobren el mismo adeudo al mismo tiempo."""
    if lock:
        query("SELECT id FROM connections WHERE id = %s FOR UPDATE", (connection_id,))
    return query(
        """SELECT c.id, c.connection_number, c.meter_number, cu.full_name,
                  b.total_paid, b.balance
           FROM connections c
           JOIN customers cu ON cu.id = c.customer_id
           JOIN connection_balances b ON b.connection_id = c.id
           WHERE c.id = %s""",
        (connection_id,), one=True,
    )


def pending_months(connection):
    charges = query("SELECT period, amount FROM charges WHERE connection_id = %s",
                    (connection["id"],))
    return unpaid_periods([(c["period"], c["amount"]) for c in charges],
                          connection["total_paid"])


@bp.route("/payments")
def index():
    search = request.args.get("q", "").strip().upper()
    if search:
        found = query("SELECT id FROM connections WHERE connection_number = %s OR meter_number = %s",
                      (search, search), one=True)
        if found:
            return redirect(url_for("payments.new_payment", connection_id=found["id"]))
        flash(f"No se encontró la toma o medidor '{search}'.", "error")

    recent = query(
        """SELECT p.id, p.amount, p.paid_at, c.connection_number, cu.full_name,
                  u.full_name AS received_by
           FROM payments p
           JOIN connections c ON c.id = p.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           JOIN system_users u ON u.id = p.received_by
           ORDER BY p.paid_at DESC, p.id DESC LIMIT 30"""
    )
    return render_template("payments/list.html", payments=recent, search=search,
                           today=date.today().isoformat())


@bp.route("/payments/new/<int:connection_id>", methods=["GET", "POST"])
def new_payment(connection_id):
    connection = connection_with_balance(connection_id)
    if connection is None:
        abort(404)

    if request.method == "POST":
        try:
            # Termina la transacción de la lectura anterior para que el saldo se
            # lea después de obtener el bloqueo y no de una "foto" vieja.
            rollback()
            connection = connection_with_balance(connection_id, lock=True)
            amount = validate_payment(request.form.get("amount", ""), connection["balance"])
            notes = request.form.get("notes", "").strip()[:200] or None
            payment_id = execute(
                """INSERT INTO payments (connection_id, amount, received_by, notes)
                   VALUES (%s, %s, %s, %s)""",
                (connection_id, amount, g.user["id"], notes),
            )
            commit()
            flash(f"Pago registrado con folio {payment_id:06d}.", "success")
            return redirect(url_for("payments.receipt", payment_id=payment_id))
        except BillingError as exc:
            rollback()
            flash(str(exc), "error")

    return render_template("payments/form.html", connection=connection,
                           pending=pending_months(connection))


@bp.route("/payments/<int:payment_id>/receipt")
def receipt(payment_id):
    payment = query(
        """SELECT p.*, c.connection_number, c.meter_number, cu.full_name,
                  u.full_name AS cashier
           FROM payments p
           JOIN connections c ON c.id = p.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           JOIN system_users u ON u.id = p.received_by
           WHERE p.id = %s""",
        (payment_id,), one=True,
    )
    if payment is None:
        abort(404)

    # Saldo justo después de este pago (cargos hasta esa fecha - pagos hasta este folio)
    balance_after = query(
        """SELECT
             (SELECT COALESCE(SUM(amount), 0) FROM charges
               WHERE connection_id = %s AND created_at <= %s)
           - (SELECT COALESCE(SUM(amount), 0) FROM payments
               WHERE connection_id = %s AND id <= %s) AS balance""",
        (payment["connection_id"], payment["paid_at"], payment["connection_id"], payment_id),
        one=True,
    )["balance"]
    return render_template("payments/receipt.html", payment=payment, balance_after=balance_after)
