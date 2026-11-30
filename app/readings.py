"""Captura de lecturas mensuales del medidor y generacion del cargo."""
import pymysql
from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from .billing import (BillingError, Tariff, calculate_charge, calculate_consumption,
                      current_period, validate_new_reading_period, validate_period)
from .db import commit, execute, query, rollback

bp = Blueprint("readings", __name__)


def get_current_tariff():
    row = query(
        """SELECT * FROM tariffs WHERE valid_from <= CURDATE()
           ORDER BY valid_from DESC, id DESC LIMIT 1""",
        one=True,
    )
    if row is None:
        abort(500, "No hay una tarifa configurada.")
    return row


def tariff_from_row(row):
    return Tariff.from_row(row)


def get_last_reading(connection):
    last = query(
        """SELECT period, value_m3 FROM readings
           WHERE connection_id = %s ORDER BY period DESC LIMIT 1""",
        (connection["id"],), one=True,
    )
    if last:
        return last["period"], last["value_m3"]
    return None, connection["initial_reading"]


@bp.route("/readings")
def index():
    try:
        period = validate_period(request.args.get("period") or current_period())
    except BillingError as exc:
        flash(str(exc), "error")
        period = current_period()

    rows = query(
        """
        SELECT c.id, c.connection_number, c.meter_number, cu.full_name,
               r.value_m3, ch.consumption_m3, ch.amount
        FROM connections c
        JOIN customers cu ON cu.id = c.customer_id
        LEFT JOIN readings r ON r.connection_id = c.id AND r.period = %s
        LEFT JOIN charges ch ON ch.reading_id = r.id
        WHERE c.status = 'activa'
        ORDER BY (r.id IS NOT NULL), c.connection_number
        """,
        (period,),
    )
    pending = sum(1 for r in rows if r["value_m3"] is None)
    return render_template("readings/list.html", rows=rows, period=period, pending=pending)


@bp.route("/readings/new/<int:connection_id>", methods=["GET", "POST"])
def new_reading(connection_id):
    connection = query(
        """SELECT c.*, cu.full_name FROM connections c
           JOIN customers cu ON cu.id = c.customer_id WHERE c.id = %s""",
        (connection_id,), one=True,
    )
    if connection is None:
        abort(404)
    if connection["status"] != "activa":
        flash("La toma está suspendida; no se pueden capturar lecturas.", "error")
        return redirect(url_for("customers.connection_detail", connection_id=connection_id))

    tariff_row = get_current_tariff()
    last_period, last_value = get_last_reading(connection)
    period = request.values.get("period") or current_period()

    if request.method == "POST":
        try:
            period = validate_new_reading_period(request.form.get("period"), last_period)
            value_text = request.form.get("value_m3", "").strip()
            if not value_text.isdigit():
                raise BillingError("La lectura debe ser un número entero de m³.")
            value = int(value_text)
            consumption = calculate_consumption(last_value, value)
            amount = calculate_charge(consumption, tariff_from_row(tariff_row))

            # Lectura y cargo se guardan juntos o no se guarda nada
            reading_id = execute(
                """INSERT INTO readings (connection_id, period, value_m3, captured_by)
                   VALUES (%s, %s, %s, %s)""",
                (connection_id, period, value, g.user["id"]),
            )
            execute(
                """INSERT INTO charges
                   (connection_id, reading_id, period, consumption_m3, amount, tariff_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (connection_id, reading_id, period, consumption, amount, tariff_row["id"]),
            )
            commit()
            flash(f"Lectura guardada: {consumption} m³, cargo de ${amount:,.2f} "
                  f"para la toma {connection['connection_number']} ({period}).", "success")
            return redirect(url_for("readings.index", period=period))
        except BillingError as exc:
            flash(str(exc), "error")
        except pymysql.err.IntegrityError:
            rollback()
            flash("Esa toma ya tiene lectura para ese periodo.", "error")

    return render_template("readings/form.html", connection=connection, tariff=tariff_row,
                           tariff_text=tariff_from_row(tariff_row).describe(),
                           last_period=last_period, last_value=last_value, period=period)
