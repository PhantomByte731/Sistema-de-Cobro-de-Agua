"""Consultas que arman el "estado de cuenta" de las tomas: qué se cobró cada mes,
cuándo se pagó y quién lo recibió. Lo usan la tarjeta anual y los reportes."""
from collections import defaultdict

from .billing import allocate_payments
from .db import query


def allocations(connection_id=None):
    """{connection_id: {periodo: estado}} aplicando los pagos a los meses más antiguos."""
    where = " WHERE connection_id = %s" if connection_id else ""
    params = (connection_id,) if connection_id else ()
    charges = defaultdict(list)
    for row in query("SELECT connection_id, period, amount FROM charges" + where, params):
        charges[row["connection_id"]].append((row["period"], row["amount"]))
    payments = defaultdict(list)
    for row in query(
        """SELECT p.connection_id, p.paid_at, p.amount, u.full_name AS received_by
           FROM payments p JOIN system_users u ON u.id = p.received_by"""
        + where.replace("connection_id", "p.connection_id"),
        params,
    ):
        payments[row["connection_id"]].append((row["paid_at"], row["amount"], row["received_by"]))
    return {cid: allocate_payments(charges[cid], payments[cid]) for cid in charges}


def month_status(entry):
    """Texto corto para la columna Estado de la tarjeta y los reportes."""
    if entry is None:
        return ""
    if entry["paid_on"]:
        return "Pagado"
    if entry["paid"] > 0:
        return f"Abono ${entry['paid']:,.2f}"
    return "Pendiente"
