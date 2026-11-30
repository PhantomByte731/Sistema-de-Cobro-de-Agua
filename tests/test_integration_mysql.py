"""Prueba de punta a punta contra un MySQL real.

Se omite por defecto. Para correrla (crea y borra la base `agua_test`):

    docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
    $env:RUN_DB_TESTS="1"; $env:TEST_DB_ROOT_PASSWORD="<MYSQL_ROOT_PASSWORD de tu .env>"
    python -m pytest tests/test_integration_mysql.py -v
"""
import os
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pymysql
import pytest
from openpyxl import load_workbook

from app import create_app

pytestmark = pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1",
                                reason="Define RUN_DB_TESTS=1 para usar MySQL real")

ROOT = Path(__file__).resolve().parent.parent
TEST_DB = "agua_test"


def db_settings():
    return {
        "host": os.environ.get("TEST_DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("TEST_DB_PORT", "3306")),
        "user": "root",
        "password": os.environ.get("TEST_DB_ROOT_PASSWORD", ""),
    }


def run_sql_file(cursor, path):
    for statement in path.read_text(encoding="utf-8").split(";\n"):
        if statement.strip():
            cursor.execute(statement)


@pytest.fixture(scope="module")
def client():
    cfg = db_settings()
    conn = pymysql.connect(**cfg, charset="utf8mb4", autocommit=True)
    with conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
        cur.execute(f"CREATE DATABASE {TEST_DB} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cur.execute(f"USE {TEST_DB}")
        for name in ("schema.sql", "base.sql", "seed.sql"):
            run_sql_file(cur, ROOT / "db" / name)

    app = create_app({
        "TESTING": True, "SECRET_KEY": "test", "CSRF_ENABLED": False,
        "DB_HOST": cfg["host"], "DB_PORT": cfg["port"], "DB_USER": cfg["user"],
        "DB_PASSWORD": cfg["password"], "DB_NAME": TEST_DB,
    })
    test_client = app.test_client()
    resp = test_client.post("/login", data={"username": "admin", "password": "Admin123!"})
    assert resp.status_code == 302
    yield test_client

    with conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
    conn.close()


def fetch_one(sql, params=()):
    conn = pymysql.connect(**db_settings(), database=TEST_DB,
                           cursorclass=pymysql.cursors.DictCursor)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
    conn.close()
    return row


@pytest.mark.parametrize("url", [
    "/", "/customers", "/customers?q=T-001", "/customers/1", "/connections/4",
    "/readings?period=2026-11", "/payments", "/reports/debts",
    "/reports/monthly?period=2026-11", "/admin/tariff", "/admin/users",
    "/payments/1/receipt", "/connections/4/card?year=2026",
])
def test_pages_render(client, url):
    assert client.get(url).status_code == 200


def test_seed_charges_follow_the_tariff(client):
    from app.billing import Tariff, calculate_charge
    tariff = Tariff.from_row(fetch_one("SELECT * FROM tariffs WHERE id = 1"))
    conn = pymysql.connect(**db_settings(), database=TEST_DB, cursorclass=pymysql.cursors.DictCursor)
    with conn.cursor() as cur:
        cur.execute("SELECT consumption_m3, amount FROM charges")
        rows = cur.fetchall()
    conn.close()
    assert rows and all(calculate_charge(r["consumption_m3"], tariff) == r["amount"] for r in rows)


EXPORTS = [
    ("/reports/debts/export", ["Adeudos"]),
    ("/reports/monthly/export", ["Resumen", "Lecturas 2026-11", "Pagos 2026-11", "Morosos"]),
    ("/reports/cash/export", ["Pagos", "Por día", "Por cajero"]),
    ("/connections/4/card", ["Tarjeta 2026"]),
]
QUERY = {"/reports/monthly/export": "?period=2026-11",
         "/reports/cash/export": "?start=2026-10-01&end=2026-11-30",
         "/connections/4/card": "?year=2026"}


@pytest.mark.parametrize("url, sheets", EXPORTS)
def test_excel_exports(client, url, sheets):
    resp = client.get(f"{url}.xlsx{QUERY.get(url, '')}")
    assert resp.status_code == 200
    assert resp.mimetype.endswith("spreadsheetml.sheet")
    assert "attachment" in resp.headers["Content-Disposition"]
    wb = load_workbook(BytesIO(resp.data))
    assert wb.sheetnames == sheets
    assert wb[sheets[0]]["A1"].value  # encabezado institucional


@pytest.mark.parametrize("url, _sheets", EXPORTS)
def test_pdf_exports(client, url, _sheets):
    resp = client.get(f"{url}.pdf{QUERY.get(url, '')}")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF")


def table_rows(ws, first_header):
    """Renglones de datos debajo del encabezado de la tabla (sin la fila TOTAL)."""
    top = next(c.row for c in ws["A"] if c.value == first_header)
    return [r for r in ws.iter_rows(min_row=top + 1, values_only=True)
            if r[0] not in (None, "TOTAL") and not str(r[0]).startswith(("Generado", "Los pagos"))]


def test_monthly_export_matches_database(client):
    wb = load_workbook(BytesIO(client.get("/reports/monthly/export.xlsx?period=2026-10").data))
    rows = table_rows(wb["Lecturas 2026-10"], "No. tarjeta")
    expected = fetch_one("SELECT SUM(amount) AS t, COUNT(*) AS n FROM charges WHERE period = '2026-10'")
    assert len(rows) == expected["n"]
    assert Decimal(str(sum(r[5] for r in rows))).quantize(Decimal("0.01")) == expected["t"]
    for r in rows:   # lectura actual - lectura anterior = consumo
        assert r[3] - r[2] == r[4]


def test_card_matches_database(client):
    wb = load_workbook(BytesIO(client.get("/connections/4/card.xlsx?year=2026").data))
    rows = table_rows(wb["Tarjeta 2026"], "Mes")
    assert [r[0] for r in rows] == ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
                                    "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    billed = fetch_one("SELECT SUM(amount) AS t FROM charges "
                       "WHERE connection_id = 4 AND period LIKE %s", ("2026-%",))["t"]
    assert Decimal(str(sum(r[3] or 0 for r in rows))).quantize(Decimal("0.01")) == billed
    assert rows[0][7] == "Pagado" and rows[-1][1] is None   # diciembre aun sin lectura


def test_capture_reading_generates_charge(client):
    last = fetch_one("SELECT MAX(value_m3) AS v FROM readings WHERE connection_id = 1")["v"]
    resp = client.post("/readings/new/1", data={"period": "2027-01", "value_m3": last + 14})
    assert resp.status_code == 302
    charge = fetch_one("SELECT consumption_m3, amount FROM charges "
                       "WHERE connection_id = 1 AND period = '2027-01'")
    assert charge == {"consumption_m3": 14, "amount": Decimal("70.00")}


def test_duplicate_reading_is_rejected(client):
    client.post("/readings/new/1", data={"period": "2027-01", "value_m3": 999})
    count = fetch_one("SELECT COUNT(*) AS n FROM readings "
                      "WHERE connection_id = 1 AND period = '2027-01'")["n"]
    assert count == 1


def test_payment_reduces_balance_and_shows_receipt(client):
    before = fetch_one("SELECT balance FROM connection_balances WHERE connection_id = 4")["balance"]
    resp = client.post("/payments/new/4", data={"amount": "20.00"})
    assert resp.status_code == 302 and "/receipt" in resp.headers["Location"]
    after = fetch_one("SELECT balance FROM connection_balances WHERE connection_id = 4")["balance"]
    assert after == before - Decimal("20.00")
    assert client.get(resp.headers["Location"]).status_code == 200


def test_overpayment_is_rejected(client):
    before = fetch_one("SELECT balance FROM connection_balances WHERE connection_id = 4")["balance"]
    client.post("/payments/new/4", data={"amount": str(before + 1)})
    after = fetch_one("SELECT balance FROM connection_balances WHERE connection_id = 4")["balance"]
    assert after == before
