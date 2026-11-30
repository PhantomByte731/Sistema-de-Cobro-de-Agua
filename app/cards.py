"""Tarjeta anual de control por toma: la versión digital de la tarjeta de papel
de la comisión (mes, lectura, consumo, importe, fecha de pago, quién recibió y recargos)."""
from datetime import date
from decimal import Decimal

from flask import Blueprint, abort, render_template, request

from .billing import MONTHS
from .db import query
from .exports import Column, Document, Sheet, export_response
from .ledger import allocations, month_status

bp = Blueprint("cards", __name__)

CARD_COLUMNS = [
    Column("Mes", "month", width=13),
    Column("Lectura (m³)", "value_m3", "int", width=12),
    Column("Consumo (m³)", "consumption_m3", "int", width=12, total=True),
    Column("Importe", "amount", "money", width=12, total=True),
    Column("Recargos", "surcharge", "money", width=11, total=True),
    Column("Fecha de pago", "paid_on", "date", width=13),
    Column("Recibió", "received_by", width=18),
    Column("Estado", "status", width=15),
]


def card_data(connection_id, year):
    connection = query(
        """SELECT c.*, cu.full_name, cu.phone, b.balance
           FROM connections c
           JOIN customers cu ON cu.id = c.customer_id
           JOIN connection_balances b ON b.connection_id = c.id
           WHERE c.id = %s""",
        (connection_id,), one=True,
    )
    if connection is None:
        abort(404)

    readings = {r["period"]: r for r in query(
        """SELECT ch.period, r.value_m3, ch.consumption_m3, ch.amount
           FROM charges ch JOIN readings r ON r.id = ch.reading_id
           WHERE ch.connection_id = %s AND ch.period LIKE %s""",
        (connection_id, f"{year}-%"),
    )}
    status = allocations(connection_id).get(connection_id, {})

    rows = []
    for number, name in enumerate(MONTHS, start=1):
        period = f"{year}-{number:02d}"
        # Los meses sin lectura quedan en blanco, como en la tarjeta de papel
        row = dict.fromkeys(["value_m3", "consumption_m3", "amount", "surcharge", "paid_on",
                             "received_by", "status"])
        row.update({"month": name, "period": period})
        if period in readings:
            entry = status.get(period)
            paid_on = entry["paid_on"] if entry else None
            row.update(readings[period])
            row.update({
                "surcharge": Decimal("0.00"),   # la comision no aplica recargos por ahora
                "paid_on": paid_on.date() if paid_on else None,
                "received_by": entry["received_by"] if entry else None,
                "status": month_status(entry),
            })
        rows.append(row)

    billed = sum((r.get("amount") or 0 for r in rows), Decimal("0"))
    pending = sum((status[r["period"]]["amount"] - status[r["period"]]["paid"]
                   for r in rows if r["period"] in status), Decimal("0"))
    return connection, rows, billed, pending


def requested_year():
    try:
        year = int(request.args.get("year", date.today().year))
    except ValueError:
        year = date.today().year
    return year if 2000 <= year <= 2100 else date.today().year


@bp.route("/connections/<int:connection_id>/card")
def card(connection_id):
    year = requested_year()
    connection, rows, billed, pending = card_data(connection_id, year)
    return render_template("connections/card.html", connection=connection, rows=rows,
                           year=year, billed=billed, pending=pending)


@bp.route("/connections/<int:connection_id>/card.<any(xlsx, pdf):fmt>")
def card_export(connection_id, fmt):
    year = requested_year()
    connection, rows, billed, pending = card_data(connection_id, year)
    sheet = Sheet(
        title=f"Tarjeta {year}",
        heading=f"Año {year}",
        info=[
            ("Nombre", connection["full_name"]),
            ("No. tarjeta", connection["connection_number"]),
            ("No. medidor", connection["meter_number"]),
            ("Teléfono", connection["phone"] or "—"),
            ("Facturado en el año", f"${billed:,.2f}"),
            ("Pendiente del año", f"${pending:,.2f}"),
        ],
        columns=CARD_COLUMNS,
        rows=rows,
        note="Los pagos se aplican primero al mes más antiguo. La fecha de pago es el día en que el mes quedó liquidado.",
    )
    doc = Document("Tarjeta de control de agua potable", [sheet], landscape=True)
    return export_response(doc, fmt, f"tarjeta-{connection['connection_number']}-{year}")
