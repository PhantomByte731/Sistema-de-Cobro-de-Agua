from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.billing import BillingError
from app.exports import Column, Sheet, build_workbook, parse_date_range

COLUMNS = [
    Column("Toma", "toma"),
    Column("Fecha", "fecha", "datetime"),
    Column("Consumo", "m3", "int", total=True),
    Column("Monto", "monto", "money", total=True),
]
ROWS = [
    {"toma": "T-001", "fecha": datetime(2026, 11, 3, 10, 30), "m3": 14, "monto": Decimal("70.00")},
    {"toma": "T-002", "fecha": datetime(2026, 11, 4, 12, 0), "m3": 7, "monto": Decimal("50.00")},
]


def open_sheet(sheets):
    return load_workbook(BytesIO(build_workbook(sheets)))


def test_workbook_has_headers_data_and_formats():
    ws = open_sheet([Sheet("Pagos", COLUMNS, ROWS)])["Pagos"]
    assert [c.value for c in ws[1]] == ["Toma", "Fecha", "Consumo", "Monto"]
    assert ws["A2"].value == "T-001"
    assert ws["B2"].value == datetime(2026, 11, 3, 10, 30)
    assert ws["D2"].value == 70
    assert ws["D2"].number_format == '"$"#,##0.00'
    assert ws.freeze_panes == "A2"


def test_totals_row_uses_sum_formulas():
    ws = open_sheet([Sheet("Pagos", COLUMNS, ROWS)])["Pagos"]
    assert ws["A4"].value == "Total"
    assert ws["C4"].value == "=SUM(C2:C3)"
    assert ws["D4"].value == "=SUM(D2:D3)"
    assert ws["B4"].value is None


def test_heading_moves_table_down():
    ws = open_sheet([Sheet("Pagos", COLUMNS, ROWS, heading="Corte de caja")])["Pagos"]
    assert ws["A1"].value == "Corte de caja"
    assert ws["A3"].value == "Toma"
    assert ws["D6"].value == "=SUM(D4:D5)"


def test_empty_sheet_has_no_totals_row():
    ws = open_sheet([Sheet("Vacia", COLUMNS, [])])["Vacia"]
    assert ws.max_row == 1


def test_text_that_looks_like_a_formula_is_kept_as_text():
    rows = [{"toma": '=HYPERLINK("http://ejemplo.invalid","clic")', "m3": 1, "monto": 1}]
    ws = open_sheet([Sheet("Pagos", COLUMNS, rows)])["Pagos"]
    assert ws["A2"].data_type == "s"
    assert ws["A2"].value.startswith("=HYPERLINK")


def test_long_sheet_names_are_truncated_to_excel_limit():
    wb = open_sheet([Sheet("x" * 40, COLUMNS, ROWS)])
    assert wb.sheetnames == ["x" * 31]


def test_date_range_defaults_to_today():
    today = date(2026, 11, 29)
    assert parse_date_range(None, None, today) == (today, today)
    assert parse_date_range("2026-11-01", None, today) == (date(2026, 11, 1), date(2026, 11, 1))


@pytest.mark.parametrize("start, end", [
    ("2026-11-30", "2026-11-01"),   # fin antes del inicio
    ("2026-13-01", "2026-12-01"),   # fecha invalida
    ("2025-01-01", "2026-11-30"),   # mas de un ano
])
def test_invalid_date_ranges(start, end):
    with pytest.raises(BillingError):
        parse_date_range(start, end)
