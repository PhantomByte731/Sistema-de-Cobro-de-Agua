from datetime import date
from decimal import Decimal

import pytest

from app.billing import (BillingError, Tariff, calculate_charge, calculate_consumption,
                         current_period, month_range, unpaid_periods, validate_new_reading_period,
                         validate_payment, validate_period)

# Tarifa por defecto: $50 hasta 10 m3, $5 por m3 adicional
DEFAULT = Tariff(Decimal("50.00"), 10, Decimal("5.00"))


@pytest.mark.parametrize("consumption, expected", [
    (0, "50.00"),     # sin consumo se paga la cuota base
    (7, "50.00"),
    (10, "50.00"),    # el limite exacto sigue en cuota base
    (11, "55.00"),    # primer m3 excedente
    (14, "70.00"),    # 50 + 4 x 5
    (25, "125.00"),   # 50 + 15 x 5
])
def test_charge_with_default_tariff(consumption, expected):
    assert calculate_charge(consumption, DEFAULT) == Decimal(expected)


def test_charge_uses_configured_tariff():
    tariff = Tariff(Decimal("80.00"), 15, Decimal("7.50"))
    assert calculate_charge(18, tariff) == Decimal("102.50")


def test_negative_consumption_is_rejected():
    with pytest.raises(BillingError):
        calculate_charge(-1, DEFAULT)


def test_consumption_is_difference_between_readings():
    assert calculate_consumption(120, 134) == 14
    assert calculate_consumption(120, 120) == 0


def test_reading_lower_than_previous_is_rejected():
    with pytest.raises(BillingError, match="no puede ser menor"):
        calculate_consumption(150, 149)


@pytest.mark.parametrize("text", ["2026-13", "2026-1", "26-11", "", "noviembre"])
def test_invalid_periods(text):
    with pytest.raises(BillingError):
        validate_period(text)


def test_current_period_format():
    assert current_period(date(2026, 3, 9)) == "2026-03"


def test_month_range_handles_december():
    assert month_range("2026-11") == (date(2026, 11, 1), date(2026, 12, 1))
    assert month_range("2026-12") == (date(2026, 12, 1), date(2027, 1, 1))


def test_readings_must_be_captured_in_order():
    assert validate_new_reading_period("2026-12", "2026-11") == "2026-12"
    assert validate_new_reading_period("2026-01", None) == "2026-01"
    with pytest.raises(BillingError):
        validate_new_reading_period("2026-11", "2026-11")  # duplicado
    with pytest.raises(BillingError):
        validate_new_reading_period("2026-10", "2026-11")  # mes anterior


def test_unpaid_periods_apply_payments_to_oldest_first():
    charges = [("2026-11", "70.00"), ("2026-09", "50.00"), ("2026-10", "60.00")]
    pending = unpaid_periods(charges, "80.00")
    # 80 cubre septiembre (50) y 30 de octubre; quedan 30 de octubre y noviembre completo
    assert pending == [
        {"period": "2026-10", "amount": Decimal("60.00"), "pending": Decimal("30.00")},
        {"period": "2026-11", "amount": Decimal("70.00"), "pending": Decimal("70.00")},
    ]


def test_unpaid_periods_empty_when_fully_paid():
    assert unpaid_periods([("2026-09", "50.00")], "50.00") == []


@pytest.mark.parametrize("amount, balance, expected", [
    ("70", "70.00", Decimal("70.00")),    # pago total
    ("20.5", "70.00", Decimal("20.50")),  # pago parcial
])
def test_valid_payments(amount, balance, expected):
    assert validate_payment(amount, balance) == expected


@pytest.mark.parametrize("amount", ["0", "-10", "abc", "", "NaN", "Infinity", "70.01"])
def test_invalid_payments(amount):
    with pytest.raises(BillingError):
        validate_payment(amount, "70.00")
