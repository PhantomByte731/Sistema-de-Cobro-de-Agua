from werkzeug.datastructures import MultiDict

from app.customers import validate_connection, validate_customer
from conftest import login_as


def test_customer_requires_name():
    _, errors = validate_customer(MultiDict({"full_name": "  ", "phone": ""}))
    assert errors == ["El nombre es obligatorio."]


def test_customer_phone_is_optional_and_validated():
    data, errors = validate_customer(MultiDict({"full_name": "Titular Ejemplo", "phone": ""}))
    assert errors == [] and data["phone"] is None
    _, errors = validate_customer(MultiDict({"full_name": "Titular Ejemplo", "phone": "abc"}))
    assert len(errors) == 1


def test_connection_is_normalized():
    data, errors = validate_connection(MultiDict({
        "connection_number": " t-010 ", "meter_number": "med-1010", "initial_reading": "25"}))
    assert errors == []
    assert data == {"connection_number": "T-010", "meter_number": "MED-1010", "initial_reading": 25}


def test_connection_rejects_negative_initial_reading():
    _, errors = validate_connection(MultiDict({
        "connection_number": "T-1", "meter_number": "M-1", "initial_reading": "-5"}))
    assert len(errors) == 1


def test_cashier_cannot_create_customers(client):
    login_as(client, 2)
    assert client.get("/customers/new").status_code == 403
