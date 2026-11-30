"""Exportación de reportes a Excel (.xlsx) con openpyxl.

Las hojas se describen con datos (columnas + filas) y este módulo se encarga
del formato: encabezados, moneda, fechas, filtros y fila de totales con
fórmulas =SUM() para que el archivo siga sirviendo al editarlo en Excel.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from io import BytesIO

from flask import send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .billing import BillingError

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_RANGE_DAYS = 366

NUMBER_FORMATS = {
    "money": '"$"#,##0.00',
    "int": "#,##0",
    "date": "dd/mm/yyyy",
    "datetime": "dd/mm/yyyy hh:mm",
}
HEADER_FILL = PatternFill("solid", fgColor="0B6E99")
HEADER_FONT = Font(bold=True, color="FFFFFF")
BOLD = Font(bold=True)


@dataclass
class Column:
    header: str
    key: str
    kind: str = "text"      # text | int | money | date | datetime
    width: int = 14
    total: bool = False     # agrega =SUM() al final de la columna


@dataclass
class Sheet:
    title: str
    columns: list
    rows: list
    heading: str = ""       # titulo descriptivo arriba de la tabla


def write_value(cell, value, kind):
    if value is None:
        return
    if kind == "text":
        # Siempre como texto: un nombre que empiece con "=" no debe volverse
        # una formula al abrir el archivo (inyeccion de formulas en Excel).
        cell.value = str(value)
        cell.data_type = "s"
        return
    cell.value = value
    if kind in NUMBER_FORMATS:
        cell.number_format = NUMBER_FORMATS[kind]


def add_sheet(wb, sheet):
    ws = wb.create_sheet(sheet.title[:31])  # Excel limita los nombres a 31 caracteres
    header_row = 1
    if sheet.heading:
        ws.cell(row=1, column=1, value=sheet.heading).font = Font(bold=True, size=13)
        header_row = 3

    for col, column in enumerate(sheet.columns, start=1):
        cell = ws.cell(row=header_row, column=col, value=column.header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[get_column_letter(col)].width = column.width

    first_data = header_row + 1
    for r, row in enumerate(sheet.rows, start=first_data):
        for col, column in enumerate(sheet.columns, start=1):
            write_value(ws.cell(row=r, column=col), row.get(column.key), column.kind)
    last_data = first_data + len(sheet.rows) - 1

    if sheet.rows and any(c.total for c in sheet.columns):
        total_row = last_data + 1
        ws.cell(row=total_row, column=1, value="Total").font = BOLD
        for col, column in enumerate(sheet.columns, start=1):
            if column.total:
                letter = get_column_letter(col)
                cell = ws.cell(row=total_row, column=col,
                               value=f"=SUM({letter}{first_data}:{letter}{last_data})")
                cell.font = BOLD
                cell.number_format = NUMBER_FORMATS.get(column.kind, "General")

    last_col = get_column_letter(len(sheet.columns))
    ws.freeze_panes = ws.cell(row=first_data, column=1)
    ws.auto_filter.ref = f"A{header_row}:{last_col}{max(last_data, header_row)}"
    return ws


def build_workbook(sheets):
    """Devuelve el contenido .xlsx (bytes) con una hoja por cada Sheet."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in sheets:
        add_sheet(wb, sheet)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def xlsx_response(sheets, filename):
    return send_file(BytesIO(build_workbook(sheets)), mimetype=XLSX_MIME,
                     as_attachment=True, download_name=filename)


def parse_date_range(start_text, end_text, today=None):
    """Rango de fechas inclusivo para el corte de caja. Por defecto: hoy."""
    today = today or date.today()
    try:
        start = date.fromisoformat(start_text) if start_text else today
        end = date.fromisoformat(end_text) if end_text else start
    except ValueError:
        raise BillingError("Las fechas deben tener el formato AAAA-MM-DD.") from None
    if end < start:
        raise BillingError("La fecha final no puede ser anterior a la inicial.")
    if (end - start).days > MAX_RANGE_DAYS:
        raise BillingError("El rango no puede ser mayor a un año.")
    return start, end


def end_exclusive(end):
    """Para filtrar con paid_at < dia siguiente e incluir todo el ultimo dia."""
    return end + timedelta(days=1)
