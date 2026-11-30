"""Pantalla de inicio con indicadores generales."""
from datetime import date

from flask import Blueprint, render_template

from .db import query

bp = Blueprint("main", __name__)


@bp.route("/")
def dashboard():
    period = date.today().strftime("%Y-%m")
    stats = query(
        """
        SELECT
          (SELECT COUNT(*) FROM connections WHERE status = 'activa') AS active_connections,
          (SELECT COALESCE(SUM(balance), 0) FROM connection_balances WHERE balance > 0) AS total_debt,
          (SELECT COUNT(*) FROM connection_balances WHERE balance > 0) AS connections_with_debt,
          (SELECT COALESCE(SUM(amount), 0) FROM payments
            WHERE DATE_FORMAT(paid_at, '%%Y-%%m') = %s) AS collected_this_month,
          (SELECT COUNT(*) FROM connections c
            WHERE c.status = 'activa'
              AND NOT EXISTS (SELECT 1 FROM readings r
                              WHERE r.connection_id = c.id AND r.period = %s)) AS pending_readings
        """,
        (period, period),
        one=True,
    )
    return render_template("dashboard.html", stats=stats, period=period)
