"""Reglas de negocio del cobro de agua.

Este módulo no toca la base de datos ni Flask: son funciones puras,
fáciles de probar con pytest.

Tarifa escalonada (todos los valores los configura el administrador).
Con la tarifa por defecto, tomada de la tarjeta de control de la comision:

    0 a 10 m3   -> cuota minima de $50
    11 a 30 m3  -> $5 por m3
    31 a 40 m3  -> $6 por m3
    41 a 50 m3  -> $7 por m3   ... el precio sube $1 cada 10 m3, sin limite.

    Ejemplos: 16 m3 = $80, 43 m3 = $231, 74 m3 = $490, 82 m3 = $572.
"""
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MONTHS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
          "Septiembre", "Octubre", "Noviembre", "Diciembre"]


class BillingError(ValueError):
    """Error de validación con un mensaje listo para mostrar al usuario."""


@dataclass(frozen=True)
class Tariff:
    base_fee: Decimal              # cuota minima
    base_m3: int                   # m3 incluidos en la cuota minima
    extra_m3_price: Decimal        # precio por m3 despues de base_m3
    step_from_m3: int = 0          # a partir de este m3 el precio empieza a subir
    step_m3: int = 0               # cada cuantos m3 sube (0 = no sube)
    step_increase: Decimal = Decimal("0")   # cuanto sube el precio en cada escalon

    @classmethod
    def from_row(cls, row):
        """Crea la tarifa desde una fila de la tabla tariffs."""
        return cls(row["base_fee"], row["base_m3"], row["extra_m3_price"],
                   row["step_from_m3"], row["step_m3"], row["step_increase"])

    def describe(self):
        text = f"${self.base_fee:,.2f} hasta {self.base_m3} m³; ${self.extra_m3_price:,.2f} por m³"
        if self.step_m3 and self.step_increase:
            text += (f" de {self.base_m3 + 1} a {max(self.base_m3, self.step_from_m3)} m³;"
                     f" después sube ${self.step_increase:,.2f} cada {self.step_m3} m³")
        else:
            text += " adicional"
        return text + "."


def to_money(value):
    """Convierte a Decimal con 2 decimales. Lanza BillingError si no es un número válido."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError):
        raise BillingError("El monto no es un número válido.") from None
    if not amount.is_finite():
        raise BillingError("El monto no es un número válido.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_consumption(previous_m3, current_m3):
    """m3 consumidos entre dos lecturas. El medidor nunca retrocede."""
    if current_m3 < 0:
        raise BillingError("La lectura no puede ser negativa.")
    if current_m3 < previous_m3:
        raise BillingError(
            f"La lectura ({current_m3} m³) no puede ser menor que la anterior ({previous_m3} m³)."
        )
    return current_m3 - previous_m3


def charge_breakdown(consumption_m3, tariff):
    """Desglose del cobro por rangos, p. ej. para 43 m3:
        0-10 m3 cuota minima $50 | 11-30: 20 x $5 | 31-40: 10 x $6 | 41-43: 3 x $7
    Devuelve una lista de dicts: from_m3, to_m3, m3, price (None en la cuota minima), subtotal.
    """
    if consumption_m3 < 0:
        raise BillingError("El consumo no puede ser negativo.")
    base_fee = Decimal(tariff.base_fee)
    rows = [{"from_m3": 0, "to_m3": tariff.base_m3, "m3": min(consumption_m3, tariff.base_m3),
             "price": None, "subtotal": base_fee}]

    price = Decimal(tariff.extra_m3_price)
    start = tariff.base_m3  # ultimo m3 ya cobrado
    # Tramo a precio inicial (hasta donde empiezan los escalones)
    flat_end = max(start, tariff.step_from_m3) if tariff.step_m3 else consumption_m3
    while start < consumption_m3:
        end = min(consumption_m3, flat_end) if start < flat_end else min(consumption_m3, start + tariff.step_m3)
        if start >= flat_end:
            price += Decimal(tariff.step_increase)
        rows.append({"from_m3": start + 1, "to_m3": end, "m3": end - start, "price": price,
                     "subtotal": (end - start) * price})
        start = end
    return rows


def calculate_charge(consumption_m3, tariff):
    """Monto a cobrar por un consumo con la tarifa dada."""
    total = sum(row["subtotal"] for row in charge_breakdown(consumption_m3, tariff))
    return Decimal(total).quantize(CENT, rounding=ROUND_HALF_UP)


def current_period(today=None):
    return (today or date.today()).strftime("%Y-%m")


def validate_period(text):
    text = (text or "").strip()
    if not PERIOD_RE.match(text):
        raise BillingError("El periodo debe tener el formato AAAA-MM, por ejemplo 2026-11.")
    return text


def month_range(period):
    """'2026-11' -> (date(2026, 11, 1), date(2026, 12, 1)) para filtrar por rango de fechas."""
    year, month = map(int, validate_period(period).split("-"))
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


def validate_new_reading_period(period, last_period):
    """Las lecturas se capturan en orden: no se puede repetir ni regresar a un mes anterior."""
    period = validate_period(period)
    if last_period and period <= last_period:  # 'AAAA-MM' se compara bien como texto
        raise BillingError(
            f"Ya existe una lectura de {last_period}. Solo se pueden capturar periodos posteriores."
        )
    return period


def unpaid_periods(charges, total_paid):
    """Reparte los pagos sobre los cargos, del mes más antiguo al más reciente (FIFO).

    charges: iterable de (periodo, monto). Devuelve los meses con saldo pendiente.
    """
    remaining = to_money(total_paid)
    pending_list = []
    for period, amount in sorted(charges):
        amount = to_money(amount)
        covered = min(amount, remaining)
        remaining -= covered
        pending = amount - covered
        if pending > 0:
            pending_list.append({"period": period, "amount": amount, "pending": pending})
    return pending_list


def allocate_payments(charges, payments):
    """Aplica cada pago, en orden de fecha, a los meses mas antiguos (FIFO).

    charges:  iterable de (periodo, monto)
    payments: iterable de (fecha, monto, quien_recibio)
    Devuelve {periodo: {"paid": pagado, "paid_on": fecha en que quedo liquidado o None,
                        "received_by": quien recibio el pago que lo liquido}}
    Es lo que se anota en la tarjeta: en que fecha se pago cada mes.
    """
    status = {}
    queue = []
    for period, amount in sorted(charges):
        status[period] = {"amount": to_money(amount), "paid": Decimal("0.00"),
                          "paid_on": None, "received_by": None}
        queue.append(period)

    position = 0
    for paid_at, amount, received_by in sorted(payments, key=lambda p: p[0]):
        left = to_money(amount)
        while left > 0 and position < len(queue):
            entry = status[queue[position]]
            applied = min(left, entry["amount"] - entry["paid"])
            entry["paid"] += applied
            left -= applied
            if entry["paid"] >= entry["amount"]:
                entry["paid_on"] = paid_at
                entry["received_by"] = received_by
                position += 1
    return status


def validate_payment(amount_text, balance):
    """Valida un pago: positivo y sin exceder el adeudo actual."""
    amount = to_money(amount_text)
    balance = to_money(balance)
    if amount <= 0:
        raise BillingError("El pago debe ser mayor a $0.00.")
    if amount > balance:
        raise BillingError(f"El pago no puede ser mayor al adeudo actual (${balance:,.2f}).")
    return amount
