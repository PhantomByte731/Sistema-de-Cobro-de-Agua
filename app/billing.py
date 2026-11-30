"""Reglas de negocio del cobro de agua.

Este módulo no toca la base de datos ni Flask: son funciones puras,
fáciles de probar con pytest.

Formula de tarifa (valores configurables por el administrador):
    consumo <= base_m3  ->  cobro = base_fee
    consumo >  base_m3  ->  cobro = base_fee + (consumo - base_m3) * extra_m3_price
Con la tarifa por defecto: $50 hasta 10 m3 y $5 por cada m3 adicional.
"""
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class BillingError(ValueError):
    """Error de validación con un mensaje listo para mostrar al usuario."""


@dataclass(frozen=True)
class Tariff:
    base_fee: Decimal
    base_m3: int
    extra_m3_price: Decimal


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


def calculate_charge(consumption_m3, tariff):
    """Monto a cobrar por un consumo con la tarifa dada."""
    if consumption_m3 < 0:
        raise BillingError("El consumo no puede ser negativo.")
    extra_m3 = max(0, consumption_m3 - tariff.base_m3)
    amount = Decimal(tariff.base_fee) + extra_m3 * Decimal(tariff.extra_m3_price)
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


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


def validate_payment(amount_text, balance):
    """Valida un pago: positivo y sin exceder el adeudo actual."""
    amount = to_money(amount_text)
    balance = to_money(balance)
    if amount <= 0:
        raise BillingError("El pago debe ser mayor a $0.00.")
    if amount > balance:
        raise BillingError(f"El pago no puede ser mayor al adeudo actual (${balance:,.2f}).")
    return amount
