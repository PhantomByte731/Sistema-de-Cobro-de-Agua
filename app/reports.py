"""Reportes: adeudos por toma y resumen mensual, en pantalla y en Excel."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from .billing import BillingError, current_period, month_range, unpaid_periods, validate_period
from .db import query
from .exports import Column, Sheet, end_exclusive, parse_date_range, xlsx_response

bp = Blueprint("reports", __name__, url_prefix="/reports")

CONNECTIONS_SQL = """
    SELECT c.id, c.connection_number, c.status, cu.full_name, cu.phone,
           b.total_paid, b.balance
    FROM connections c
    JOIN customers cu ON cu.id = c.customer_id
    JOIN connection_balances b ON b.connection_id = c.id
"""


def charges_by_connection(max_period=None):
    sql = "SELECT connection_id, period, amount FROM charges"
    rows = query(sql + " WHERE period <= %s", (max_period,)) if max_period else query(sql)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["connection_id"]].append((row["period"], row["amount"]))
    return grouped


def requested_period():
    try:
        return validate_period(request.args.get("period") or current_period())
    except BillingError as exc:
        flash(str(exc), "error")
        return current_period()


# ---------- Adeudos ----------

def debts_data():
    connections = query(CONNECTIONS_SQL + " WHERE b.balance > 0 ORDER BY b.balance DESC")
    charges = charges_by_connection()
    for conn in connections:
        months = unpaid_periods(charges[conn["id"]], conn["total_paid"])
        conn["months_owed"] = len(months)
        conn["oldest_period"] = months[0]["period"] if months else None
    total = sum((c["balance"] for c in connections), Decimal("0"))
    return connections, total


@bp.route("/debts")
def debts():
    connections, total = debts_data()
    return render_template("reports/debts.html", connections=connections, total=total)


@bp.route("/debts/export.xlsx")
def debts_export():
    connections, _ = debts_data()
    today = date.today()
    sheet = Sheet(
        title="Adeudos",
        heading=f"Adeudos al {today.strftime('%d/%m/%Y')}",
        columns=[
            Column("Toma", "connection_number", width=10),
            Column("Titular", "full_name", width=30),
            Column("Teléfono", "phone", width=15),
            Column("Estado", "status", width=12),
            Column("Meses", "months_owed", "int", width=8),
            Column("Desde", "oldest_period", width=10),
            Column("Adeudo", "balance", "money", width=14, total=True),
        ],
        rows=connections,
    )
    return xlsx_response([sheet], f"adeudos-{today.isoformat()}.xlsx")


# ---------- Reporte mensual ----------

def monthly_data(period):
    start, end = month_range(period)
    billed = query(
        """SELECT COUNT(*) AS readings,
                  COALESCE(SUM(consumption_m3), 0) AS m3,
                  COALESCE(SUM(amount), 0) AS amount
           FROM charges WHERE period = %s""",
        (period,), one=True,
    )
    collected = query(
        """SELECT COUNT(*) AS payments, COALESCE(SUM(amount), 0) AS amount
           FROM payments WHERE paid_at >= %s AND paid_at < %s""",
        (start, end), one=True,
    )

    # Adeudo de este mes y morosos (con adeudo de este mes o anteriores)
    charges = charges_by_connection(max_period=period)
    pending_this_month = Decimal("0")
    late = []
    for conn in query(CONNECTIONS_SQL + " ORDER BY c.connection_number"):
        months = unpaid_periods(charges[conn["id"]], conn["total_paid"])
        if not months:
            continue
        pending_this_month += sum((m["pending"] for m in months if m["period"] == period),
                                  Decimal("0"))
        conn["months"] = [m["period"] for m in months]
        conn["months_text"] = ", ".join(conn["months"])
        conn["owed"] = sum((m["pending"] for m in months), Decimal("0"))
        late.append(conn)

    return {"period": period, "start": start, "end": end, "billed": billed,
            "collected": collected, "pending_this_month": pending_this_month, "late": late}


@bp.route("/monthly")
def monthly():
    return render_template("reports/monthly.html", **monthly_data(requested_period()))


@bp.route("/monthly/export.xlsx")
def monthly_export():
    data = monthly_data(requested_period())
    period = data["period"]

    summary = [
        {"concept": "Cargos generados (lecturas)", "count": data["billed"]["readings"],
         "amount": data["billed"]["amount"]},
        {"concept": "Consumo facturado (m³)", "count": data["billed"]["m3"]},
        {"concept": "Pagos recibidos en el mes", "count": data["collected"]["payments"],
         "amount": data["collected"]["amount"]},
        {"concept": f"Pendiente de cobro de {period}", "amount": data["pending_this_month"]},
    ]
    charges = query(
        """SELECT c.connection_number, cu.full_name, r.value_m3, ch.consumption_m3, ch.amount
           FROM charges ch
           JOIN readings r ON r.id = ch.reading_id
           JOIN connections c ON c.id = ch.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           WHERE ch.period = %s ORDER BY c.connection_number""",
        (period,),
    )
    payments = payments_between(data["start"], data["end"])

    sheets = [
        Sheet("Resumen", heading=f"Reporte mensual {period}", rows=summary, columns=[
            Column("Concepto", "concept", width=34),
            Column("Cantidad", "count", "int", width=12),
            Column("Importe", "amount", "money", width=14),
        ]),
        Sheet(f"Cargos {period}", heading=f"Cargos del periodo {period}", rows=charges, columns=[
            Column("Toma", "connection_number", width=10),
            Column("Titular", "full_name", width=30),
            Column("Lectura (m³)", "value_m3", "int", width=13),
            Column("Consumo (m³)", "consumption_m3", "int", width=13, total=True),
            Column("Cargo", "amount", "money", width=14, total=True),
        ]),
        Sheet(f"Pagos {period}", heading=f"Pagos recibidos en {period}", rows=payments,
              columns=PAYMENT_COLUMNS),
        Sheet("Morosos", heading=f"Tomas con adeudo hasta {period}", rows=data["late"], columns=[
            Column("Toma", "connection_number", width=10),
            Column("Titular", "full_name", width=30),
            Column("Meses pendientes", "months_text", width=30),
            Column("Adeudo", "owed", "money", width=14, total=True),
        ]),
    ]
    return xlsx_response(sheets, f"reporte-mensual-{period}.xlsx")


# ---------- Pagos (tambien lo usa el corte de caja) ----------

PAYMENT_COLUMNS = [
    Column("Folio", "folio", width=10),
    Column("Fecha", "paid_at", "datetime", width=17),
    Column("Toma", "connection_number", width=10),
    Column("Titular", "full_name", width=30),
    Column("Recibió", "received_by", width=20),
    Column("Monto", "amount", "money", width=14, total=True),
    Column("Nota", "notes", width=30),
]


def payments_between(start, end_exclusive):
    rows = query(
        """SELECT p.id, p.paid_at, p.amount, p.notes, c.connection_number, cu.full_name,
                  u.full_name AS received_by
           FROM payments p
           JOIN connections c ON c.id = p.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           JOIN system_users u ON u.id = p.received_by
           WHERE p.paid_at >= %s AND p.paid_at < %s
           ORDER BY p.paid_at, p.id""",
        (start, end_exclusive),
    )
    for row in rows:
        row["folio"] = f"{row['id']:06d}"
    return rows


@bp.route("/cash/export.xlsx")
def cash_export():
    """Corte de caja: pagos recibidos entre dos fechas (inclusivo)."""
    try:
        start, end = parse_date_range(request.args.get("start"), request.args.get("end"))
    except BillingError as exc:
        flash(str(exc), "error")
        return redirect(url_for("payments.index"))
    stop = end_exclusive(end)

    by_day = query(
        """SELECT DATE(paid_at) AS day, COUNT(*) AS payments, SUM(amount) AS amount
           FROM payments WHERE paid_at >= %s AND paid_at < %s
           GROUP BY DATE(paid_at) ORDER BY day""",
        (start, stop),
    )
    by_cashier = query(
        """SELECT u.full_name AS cashier, COUNT(*) AS payments, SUM(p.amount) AS amount
           FROM payments p JOIN system_users u ON u.id = p.received_by
           WHERE p.paid_at >= %s AND p.paid_at < %s
           GROUP BY u.id, u.full_name ORDER BY u.full_name""",
        (start, stop),
    )
    label = f"{start.strftime('%d/%m/%Y')} al {end.strftime('%d/%m/%Y')}"
    sheets = [
        Sheet("Pagos", heading=f"Corte de caja del {label}",
              rows=payments_between(start, stop), columns=PAYMENT_COLUMNS),
        Sheet("Por día", heading=f"Cobrado por día ({label})", rows=by_day, columns=[
            Column("Fecha", "day", "date", width=12),
            Column("Pagos", "payments", "int", width=10, total=True),
            Column("Importe", "amount", "money", width=14, total=True),
        ]),
        Sheet("Por cajero", heading=f"Cobrado por cajero ({label})", rows=by_cashier, columns=[
            Column("Cajero", "cashier", width=25),
            Column("Pagos", "payments", "int", width=10, total=True),
            Column("Importe", "amount", "money", width=14, total=True),
        ]),
    ]
    return xlsx_response(sheets, f"corte-de-caja-{start.isoformat()}_{end.isoformat()}.xlsx")
