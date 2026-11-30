from decimal import Decimal

from werkzeug.datastructures import MultiDict

from app.admin import validate_new_user, validate_tariff
from conftest import login_as


def test_valid_tariff():
    data, errors = validate_tariff(MultiDict({"base_fee": "50", "base_m3": "10",
                                              "extra_m3_price": "5", "step_from_m3": "30",
                                              "step_m3": "10", "step_increase": "1"}))
    assert errors == []
    assert data == {"base_fee": Decimal("50.00"), "base_m3": 10, "extra_m3_price": Decimal("5.00"),
                    "step_from_m3": 30, "step_m3": 10, "step_increase": Decimal("1.00")}


def test_tariff_steps_are_optional():
    data, errors = validate_tariff(MultiDict({"base_fee": "50", "base_m3": "10",
                                              "extra_m3_price": "5"}))
    assert errors == [] and data["step_m3"] == 0


def test_tariff_rejects_negative_and_text():
    _, errors = validate_tariff(MultiDict({"base_fee": "-1", "base_m3": "x",
                                           "extra_m3_price": "5"}))
    assert len(errors) == 2


def test_new_user_validation():
    good = {"username": "Cajero2", "full_name": "Cajero Dos", "role": "cajero",
            "password": "una-clave-larga"}
    data, errors = validate_new_user(MultiDict(good))
    assert errors == [] and data["username"] == "cajero2"

    _, errors = validate_new_user(MultiDict({**good, "role": "root", "password": "corta"}))
    assert len(errors) == 2


def test_cashier_cannot_open_admin_section(client):
    login_as(client, 2)
    assert client.get("/admin/tariff").status_code == 403
    assert client.get("/admin/users").status_code == 403
