"""Reportes: adeudos por toma y resumen mensual."""
from collections import defaultdict
from decimal import Decimal

from flask import Blueprint, flash, render_template, request

from .billing import BillingError, current_period, month_range, unpaid_periods, validate_period
from .db import query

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


@bp.route("/debts")
def debts():
    connections = query(CONNECTIONS_SQL + " WHERE b.balance > 0 ORDER BY b.balance DESC")
    charges = charges_by_connection()
    for conn in connections:
        months = unpaid_periods(charges[conn["id"]], conn["total_paid"])
        conn["months_owed"] = len(months)
        conn["oldest_period"] = months[0]["period"] if months else None
    total = sum((c["balance"] for c in connections), Decimal("0"))
    return render_template("reports/debts.html", connections=connections, total=total)


@bp.route("/monthly")
def monthly():
    try:
        period = validate_period(request.args.get("period") or current_period())
    except BillingError as exc:
        flash(str(exc), "error")
        period = current_period()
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
        conn["owed"] = sum((m["pending"] for m in months), Decimal("0"))
        late.append(conn)

    return render_template("reports/monthly.html", period=period, billed=billed,
                           collected=collected, pending_this_month=pending_this_month,
                           late=late)
