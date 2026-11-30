from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.billing import BillingError
from app.exports import (Column, Document, Sheet, build_pdf, build_workbook, format_value,
                         parse_date_range)

COLUMNS = [
    Column("Tarjeta", "toma"),
    Column("Fecha", "fecha", "datetime"),
    Column("Consumo", "m3", "int", total=True),
    Column("Monto", "monto", "money", total=True),
]
ROWS = [
    {"toma": "081", "fecha": datetime(2026, 11, 3, 10, 30), "m3": 14, "monto": Decimal("70.00")},
    {"toma": "082", "fecha": datetime(2026, 11, 4, 12, 0), "m3": 43, "monto": Decimal("231.00")},
]


@pytest.fixture
def ctx(app):
    app.config.update(COMMITTEE_NAME="Comisión de Prueba", COMMITTEE_PLACE="Localidad X")
    with app.test_request_context("/"):
        yield


def workbook(*sheets, title="Reporte de prueba"):
    return load_workbook(BytesIO(build_workbook(Document(title, list(sheets)))))


def header_row(ws, text="Tarjeta"):
    return next(c.row for c in ws["A"] if c.value == text)


def test_excel_has_institutional_header(ctx):
    ws = workbook(Sheet("Pagos", COLUMNS, ROWS, heading="Noviembre 2026"))["Pagos"]
    assert ws["A1"].value == "COMISIÓN DE PRUEBA"
    assert ws["A2"].value == "Localidad X"
    assert ws["A3"].value == "Reporte de prueba"
    assert ws["A4"].value == "Noviembre 2026"
    assert "A1:D1" in {str(r) for r in ws.merged_cells.ranges}


def test_excel_table_data_formats_and_totals(ctx):
    ws = workbook(Sheet("Pagos", COLUMNS, ROWS))["Pagos"]
    top = header_row(ws)
    assert [c.value for c in ws[top]] == ["Tarjeta", "Fecha", "Consumo", "Monto"]
    first, last = top + 1, top + 2
    assert ws[f"A{first}"].value == "081"
    assert ws[f"B{first}"].value == datetime(2026, 11, 3, 10, 30)
    assert ws[f"D{first}"].number_format == '"$"#,##0.00'
    assert ws[f"A{last + 1}"].value == "TOTAL"
    assert ws[f"D{last + 1}"].value == f"=SUM(D{first}:D{last})"
    assert ws.freeze_panes == f"A{first}"
    assert ws.print_title_rows == f"${top}:${top}"   # encabezado repetido al imprimir


def test_excel_info_block_and_footer(ctx):
    ws = workbook(Sheet("Tarjeta", COLUMNS, ROWS, info=[("Nombre", "Titular Ejemplo")]))["Tarjeta"]
    labels = {c.value: c.row for c in ws["A"] if c.value}
    row = labels["Nombre:"]
    assert ws[f"C{row}"].value == "Titular Ejemplo"
    merged = {str(r) for r in ws.merged_cells.ranges}
    assert f"A{row}:B{row}" in merged and f"C{row}:D{row}" in merged
    assert any(str(v).startswith("Generado el") for v in labels)


def test_columns_are_wide_enough_for_their_content(ctx):
    """Evita '#####' en fechas y montos, y encabezados tapados por el filtro."""
    ws = workbook(Sheet("Pagos", COLUMNS, ROWS,
                        info=[("Total cobrado en el periodo", "$301.00")]))["Pagos"]
    widths = [ws.column_dimensions[c].width for c in "ABCD"]
    assert widths[1] >= len("03/11/2026 10:30") + 2           # fecha y hora
    assert widths[3] >= len("$301.00") + 2                     # total en moneda
    assert all(w >= len(c.header) + 4 for w, c in zip(widths, COLUMNS))
    assert widths[0] + widths[1] >= len("Total cobrado en el periodo:")


def test_excel_empty_sheet_has_no_totals(ctx):
    ws = workbook(Sheet("Vacia", COLUMNS, []))["Vacia"]
    assert "TOTAL" not in [c.value for c in ws["A"]]


def test_text_that_looks_like_a_formula_is_kept_as_text(ctx):
    rows = [{"toma": '=HYPERLINK("http://ejemplo.invalid","clic")', "m3": 1, "monto": 1}]
    ws = workbook(Sheet("Pagos", COLUMNS, rows))["Pagos"]
    cell = ws[f"A{header_row(ws) + 1}"]
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")


def test_long_sheet_names_are_truncated_to_excel_limit(ctx):
    assert workbook(Sheet("x" * 40, COLUMNS, ROWS)).sheetnames == ["x" * 31]


def test_pdf_is_generated_with_accents_and_many_rows(ctx):
    rows = ROWS * 60   # obliga a varias paginas con encabezado repetido
    pdf = build_pdf(Document("Corte de caja", [Sheet("Pagos", COLUMNS, rows,
                                                     info=[("Periodo", "Año 2026 — prueba")])]))
    assert pdf.startswith(b"%PDF")
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page>") + pdf.count(b"/Type /Page ") >= 2


@pytest.mark.parametrize("value, kind, expected", [
    (Decimal("1234.5"), "money", "$1,234.50"),
    (4631, "int", "4,631"),
    (date(2026, 1, 25), "date", "25/01/2026"),
    (None, "money", ""),
])
def test_pdf_value_formatting(value, kind, expected):
    assert format_value(value, kind) == expected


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
