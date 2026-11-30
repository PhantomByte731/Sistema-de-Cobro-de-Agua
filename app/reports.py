"""Reportes: adeudos, resumen mensual y corte de caja, en pantalla, Excel y PDF."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for

from .billing import (MONTHS, BillingError, current_period, month_range, unpaid_periods,
                      validate_period)
from .db import query
from .exports import Column, Document, Sheet, end_exclusive, export_response, parse_date_range
from .ledger import allocations, month_status

bp = Blueprint("reports", __name__, url_prefix="/reports")
FORMATS = "<any(xlsx, pdf):fmt>"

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


def period_label(period):
    year, month = period.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


# ---------- Adeudos ----------

def debts_data():
    connections = query(CONNECTIONS_SQL + " WHERE b.balance > 0 ORDER BY b.balance DESC")
    charges = charges_by_connection()
    for conn in connections:
        months = unpaid_periods(charges[conn["id"]], conn["total_paid"])
        conn["months_owed"] = len(months)
        conn["oldest_period"] = months[0]["period"] if months else None
        conn["months_text"] = ", ".join(period_label(m["period"]) for m in months)
    total = sum((c["balance"] for c in connections), Decimal("0"))
    return connections, total


@bp.route("/debts")
def debts():
    connections, total = debts_data()
    return render_template("reports/debts.html", connections=connections, total=total)


@bp.route(f"/debts/export.{FORMATS}")
def debts_export(fmt):
    connections, total = debts_data()
    today = date.today()
    sheet = Sheet(
        title="Adeudos",
        heading=f"Saldos pendientes al {today.strftime('%d/%m/%Y')}",
        info=[("Tomas con adeudo", str(len(connections))), ("Adeudo total", f"${total:,.2f}")],
        columns=[
            Column("No. tarjeta", "connection_number", width=10),
            Column("Titular", "full_name", width=26),
            Column("Teléfono", "phone", width=13),
            Column("Meses", "months_owed", "int", width=7),
            Column("Meses pendientes", "months_text", width=38),
            Column("Adeudo", "balance", "money", width=12, total=True),
        ],
        rows=connections,
        note="Los pagos se aplican primero al mes más antiguo; los meses listados son los que siguen sin liquidar.",
    )
    doc = Document("Relación de adeudos", [sheet], landscape=True)
    return export_response(doc, fmt, f"adeudos-{today.isoformat()}")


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
        conn["months_text"] = ", ".join(period_label(m) for m in conn["months"])
        conn["months_owed"] = len(months)
        conn["owed"] = sum((m["pending"] for m in months), Decimal("0"))
        late.append(conn)

    return {"period": period, "start": start, "end": end, "billed": billed,
            "collected": collected, "pending_this_month": pending_this_month, "late": late}


def monthly_charges(period):
    """Renglones del mes con la misma información que la tarjeta de cada toma."""
    rows = query(
        """SELECT c.id AS connection_id, c.connection_number, cu.full_name, r.value_m3,
                  ch.consumption_m3, ch.amount
           FROM charges ch
           JOIN readings r ON r.id = ch.reading_id
           JOIN connections c ON c.id = ch.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           WHERE ch.period = %s ORDER BY c.connection_number""",
        (period,),
    )
    status = allocations()
    for row in rows:
        entry = status.get(row["connection_id"], {}).get(period)
        row["previous_m3"] = row["value_m3"] - row["consumption_m3"]
        row["paid_on"] = entry["paid_on"].date() if entry and entry["paid_on"] else None
        row["status"] = month_status(entry)
    return rows


@bp.route("/monthly")
def monthly():
    return render_template("reports/monthly.html", **monthly_data(requested_period()))


@bp.route(f"/monthly/export.{FORMATS}")
def monthly_export(fmt):
    data = monthly_data(requested_period())
    period = data["period"]
    label = period_label(period)
    billed, collected = data["billed"], data["collected"]

    summary = [
        {"concept": "Tomas con lectura en el mes", "count": billed["readings"]},
        {"concept": "Consumo facturado (m³)", "count": billed["m3"]},
        {"concept": "Importe facturado del mes", "amount": billed["amount"]},
        {"concept": "Cobrado en el mes (todos los conceptos)", "count": collected["payments"],
         "amount": collected["amount"]},
        {"concept": f"Pendiente de cobro de {label}", "amount": data["pending_this_month"]},
        {"concept": "Tomas con adeudo a la fecha", "count": len(data["late"]),
         "amount": sum((c["owed"] for c in data["late"]), Decimal("0"))},
    ]
    sheets = [
        Sheet("Resumen", heading=label, rows=summary, columns=[
            Column("Concepto", "concept", width=40),
            Column("Cantidad", "count", "int", width=12),
            Column("Importe", "amount", "money", width=15),
        ], note="\"Cobrado en el mes\" suma los pagos recibidos en el mes, sin importar a qué mes se aplicaron."),
        Sheet(f"Lecturas {period}", heading=f"Lecturas e importes de {label}",
              rows=monthly_charges(period), columns=[
                  Column("No. tarjeta", "connection_number", width=10),
                  Column("Titular", "full_name", width=26),
                  Column("Lectura anterior", "previous_m3", "int", width=11),
                  Column("Lectura actual", "value_m3", "int", width=11),
                  Column("Consumo (m³)", "consumption_m3", "int", width=10, total=True),
                  Column("Importe", "amount", "money", width=12, total=True),
                  Column("Fecha de pago", "paid_on", "date", width=12),
                  Column("Estado", "status", width=14),
              ]),
        Sheet(f"Pagos {period}", heading=f"Pagos recibidos en {label}",
              rows=payments_between(data["start"], data["end"]), columns=PAYMENT_COLUMNS),
        Sheet("Morosos", heading=f"Tomas con adeudo hasta {label}", rows=data["late"], columns=[
            Column("No. tarjeta", "connection_number", width=10),
            Column("Titular", "full_name", width=26),
            Column("Meses", "months_owed", "int", width=7),
            Column("Meses pendientes", "months_text", width=40),
            Column("Adeudo", "owed", "money", width=12, total=True),
        ]),
    ]
    doc = Document(f"Reporte mensual de cobranza - {label}", sheets, landscape=True)
    return export_response(doc, fmt, f"reporte-mensual-{period}")


# ---------- Pagos y corte de caja ----------

PAYMENT_COLUMNS = [
    Column("Folio", "folio", width=9),
    Column("Fecha", "paid_at", "datetime", width=15),
    Column("No. tarjeta", "connection_number", width=10),
    Column("Titular", "full_name", width=26),
    Column("Recibió", "received_by", width=18),
    Column("Monto", "amount", "money", width=12, total=True),
    Column("Nota", "notes", width=20),
]


def payments_between(start, end_exclusive_date):
    rows = query(
        """SELECT p.id, p.paid_at, p.amount, p.notes, c.connection_number, cu.full_name,
                  u.full_name AS received_by
           FROM payments p
           JOIN connections c ON c.id = p.connection_id
           JOIN customers cu ON cu.id = c.customer_id
           JOIN system_users u ON u.id = p.received_by
           WHERE p.paid_at >= %s AND p.paid_at < %s
           ORDER BY p.paid_at, p.id""",
        (start, end_exclusive_date),
    )
    for row in rows:
        row["folio"] = f"{row['id']:06d}"
    return rows


@bp.route(f"/cash/export.{FORMATS}")
def cash_export(fmt):
    """Corte de caja: pagos recibidos entre dos fechas (inclusivo)."""
    try:
        start, end = parse_date_range(request.args.get("start"), request.args.get("end"))
    except BillingError as exc:
        flash(str(exc), "error")
        return redirect(url_for("payments.index"))
    stop = end_exclusive(end)

    payments = payments_between(start, stop)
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
    label = f"Del {start.strftime('%d/%m/%Y')} al {end.strftime('%d/%m/%Y')}"
    total = sum((p["amount"] for p in payments), Decimal("0"))
    info = [("Periodo", label), ("Pagos", str(len(payments))), ("Total cobrado", f"${total:,.2f}")]
    sheets = [
        Sheet("Pagos", heading="Detalle de pagos", info=info, rows=payments,
              columns=PAYMENT_COLUMNS),
        Sheet("Por día", heading="Cobrado por día", info=info, rows=by_day, columns=[
            Column("Fecha", "day", "date", width=14),
            Column("Pagos", "payments", "int", width=10, total=True),
            Column("Importe", "amount", "money", width=15, total=True),
        ]),
        Sheet("Por cajero", heading="Cobrado por cajero", info=info, rows=by_cashier, columns=[
            Column("Cajero", "cashier", width=28),
            Column("Pagos", "payments", "int", width=10, total=True),
            Column("Importe", "amount", "money", width=15, total=True),
        ]),
    ]
    doc = Document("Corte de caja", sheets, landscape=True)
    return export_response(doc, fmt, f"corte-de-caja-{start.isoformat()}_{end.isoformat()}")
