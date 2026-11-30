"""Exportación de reportes a Excel (.xlsx) y PDF.

Cada reporte se describe una sola vez como datos (Document -> Sheets -> Columns
y filas) y este módulo lo convierte a los dos formatos con el mismo diseño:

    Encabezado institucional (comisión, localidad, título del reporte)
    Bloque de datos (p. ej. titular, no. de tarjeta, periodo)
    Tabla con encabezados, bordes y renglones alternados
    Fila de totales (en Excel con fórmulas =SUM, en PDF ya calculados)
    Pie con fecha de generación, usuario y número de página
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO

from flask import current_app, g, send_file
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

from .billing import BillingError

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_RANGE_DAYS = 366

NUMBER_FORMATS = {
    "money": '"$"#,##0.00',
    "int": "#,##0",
    "date": "dd/mm/yyyy",
    "datetime": "dd/mm/yyyy hh:mm",
}
NUMERIC_KINDS = {"money", "int"}

# Paleta institucional (azul agua) compartida por Excel y PDF
BLUE = "0B4F6C"
LIGHT = "EEF3F8"
ZEBRA = "F7FAFC"
GRAY = "5F6B7A"


@dataclass
class Column:
    header: str
    key: str
    kind: str = "text"      # text | int | money | date | datetime
    width: int = 14         # ancho en caracteres (Excel) y proporcion (PDF)
    total: bool = False     # suma la columna al final


@dataclass
class Sheet:
    title: str              # nombre de la hoja de Excel
    columns: list
    rows: list
    heading: str = ""       # subtitulo de la seccion
    info: list = field(default_factory=list)   # [(etiqueta, valor)] arriba de la tabla
    note: str = ""          # aclaracion debajo de la tabla


@dataclass
class Document:
    title: str
    sheets: list
    landscape: bool = False


# ---------- Utilidades comunes ----------

def organization():
    cfg = current_app.config
    return cfg.get("COMMITTEE_NAME", "Comisión de Agua Potable"), cfg.get("COMMITTEE_PLACE", "")


def generated_label():
    user = g.get("user")
    who = f" por {user['full_name']}" if user else ""
    return f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}{who}"


def column_totals(sheet):
    totals = {}
    for column in sheet.columns:
        if column.total:
            totals[column.key] = sum((Decimal(str(r.get(column.key) or 0)) for r in sheet.rows),
                                     Decimal("0"))
    return totals


def format_value(value, kind):
    """Texto para el PDF (en Excel se guarda el valor con formato numerico)."""
    if value is None or value == "":
        return ""
    if kind == "money":
        return f"${Decimal(str(value)):,.2f}"
    if kind == "int":
        return f"{int(value):,}"
    if kind == "date":
        return value.strftime("%d/%m/%Y")
    if kind == "datetime":
        return value.strftime("%d/%m/%Y %H:%M")
    return str(value)


# ---------- Excel ----------

THIN = Side(style="thin", color="B7C4D1")
GRID = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
TOTAL_BORDER = Border(left=THIN, right=THIN, top=Side(style="medium", color=BLUE),
                      bottom=Side(style="double", color=BLUE))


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


FILTER_BUTTON = 4     # espacio que ocupa la flecha del filtro en el encabezado
MAX_WIDTH = 60


def column_widths(sheet):
    """Ancho de cada columna segun su contenido mas largo, para que Excel no
    muestre '#####' en fechas o montos ni corte los encabezados."""
    totals = column_totals(sheet)
    widths = []
    for column in sheet.columns:
        texts = [format_value(row.get(column.key), column.kind) for row in sheet.rows]
        if column.key in totals:
            texts.append(format_value(totals[column.key], column.kind))
        content = max((len(t) for t in texts), default=0)
        needed = max(column.width, round(content * 1.15) + 2, len(column.header) + FILTER_BUTTON)
        widths.append(min(needed, MAX_WIDTH))
    return widths


def ensure_label_width(ws, info):
    """Las etiquetas del bloque de datos van en A:B; si no caben se ensancha A."""
    if not info:
        return
    longest = max(len(f"{label}:") for label, _ in info) + 2
    a, b = ws.column_dimensions["A"], ws.column_dimensions["B"]
    if a.width + b.width < longest:
        a.width = longest - b.width


def merged_line(ws, row, width, text, font, height=None):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width)
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = font
    cell.alignment = Alignment(horizontal="center", vertical="center")
    if height:
        ws.row_dimensions[row].height = height


def add_sheet(wb, doc, sheet):
    ws = wb.create_sheet(sheet.title[:31])  # Excel limita los nombres a 31 caracteres
    width = max(len(sheet.columns), 4)
    org, place = organization()

    merged_line(ws, 1, width, org.upper(), Font(bold=True, size=14, color=BLUE), 22)
    row = 2
    if place:
        merged_line(ws, row, width, place, Font(size=10, color=GRAY))
        row += 1
    merged_line(ws, row, width, doc.title, Font(bold=True, size=12), 18)
    row += 1
    if sheet.heading:
        merged_line(ws, row, width, sheet.heading, Font(italic=True, size=10, color=GRAY))
        row += 1
    row += 1

    # Bloque de datos: la etiqueta ocupa A:B y el valor de C al final, para que
    # ninguno se corte aunque la primera columna de la tabla sea angosta.
    for label, value in sheet.info:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=width)
        ws.cell(row=row, column=1, value=f"{label}:").font = Font(bold=True)
        write_value(ws.cell(row=row, column=3), value, "text")
        row += 1
    if sheet.info:
        row += 1

    header_row = row
    for col, column in enumerate(sheet.columns, start=1):
        cell = ws.cell(row=header_row, column=col, value=column.header)
        cell.fill = PatternFill("solid", fgColor=BLUE)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = GRID
    for col, size in enumerate(column_widths(sheet), start=1):
        ws.column_dimensions[get_column_letter(col)].width = size
    ensure_label_width(ws, sheet.info)
    ws.row_dimensions[header_row].height = 30

    first_data = header_row + 1
    for r, data in enumerate(sheet.rows, start=first_data):
        zebra = PatternFill("solid", fgColor=ZEBRA) if (r - first_data) % 2 else None
        for col, column in enumerate(sheet.columns, start=1):
            cell = ws.cell(row=r, column=col)
            write_value(cell, data.get(column.key), column.kind)
            cell.border = GRID
            if zebra:
                cell.fill = zebra
            if column.kind in NUMERIC_KINDS:
                cell.alignment = Alignment(horizontal="right")
            elif column.kind in ("date", "datetime"):
                cell.alignment = Alignment(horizontal="center")
    last_data = first_data + len(sheet.rows) - 1
    end_row = max(last_data, header_row)

    if sheet.rows and any(c.total for c in sheet.columns):
        end_row = last_data + 1
        for col, column in enumerate(sheet.columns, start=1):
            cell = ws.cell(row=end_row, column=col)
            cell.border = TOTAL_BORDER
            cell.fill = PatternFill("solid", fgColor=LIGHT)
            cell.font = Font(bold=True)
            if col == 1:
                cell.value = "TOTAL"
            elif column.total:
                letter = get_column_letter(col)
                cell.value = f"=SUM({letter}{first_data}:{letter}{last_data})"
                cell.number_format = NUMBER_FORMATS.get(column.kind, "General")
                cell.alignment = Alignment(horizontal="right")

    note_row = end_row + 2
    if sheet.note:
        ws.cell(row=note_row, column=1, value=sheet.note).font = Font(italic=True, size=9, color=GRAY)
        note_row += 1
    ws.cell(row=note_row, column=1, value=generated_label()).font = Font(italic=True, size=9, color=GRAY)

    # Lista para imprimir: carta, ajustada al ancho, encabezado repetido en cada hoja
    ws.freeze_panes = ws.cell(row=first_data, column=1)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(sheet.columns))}{max(last_data, header_row)}"
    ws.print_title_rows = f"{header_row}:{header_row}"
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.page_setup.orientation = "landscape" if doc.landscape else "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins = PageMargins(left=0.4, right=0.4, top=0.6, bottom=0.6)
    ws.oddFooter.center.text = "Página &P de &N"
    ws.oddFooter.left.text = org
    return ws


def build_workbook(doc):
    """Devuelve el contenido .xlsx (bytes) del documento."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet in doc.sheets:
        add_sheet(wb, doc, sheet)
    org, _ = organization()
    wb.properties.title = doc.title
    wb.properties.creator = org
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ---------- PDF ----------

def latin1(text):
    """Las fuentes base del PDF usan Latin-1: se reemplazan los pocos simbolos fuera de el."""
    text = str(text).replace("—", "-").replace("–", "-").replace("⬇", "")
    return text.encode("latin-1", "replace").decode("latin-1")


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


class ReportPDF(FPDF):
    def __init__(self, doc):
        super().__init__(orientation="L" if doc.landscape else "P", unit="mm", format="Letter")
        self.doc = doc
        self.org, self.place = organization()
        self.footer_text = latin1(generated_label())
        self.set_margins(12, 12, 12)
        self.set_auto_page_break(False)
        self.set_title(latin1(doc.title))
        self.set_author(latin1(self.org))

    def header(self):
        self.set_text_color(*rgb(BLUE))
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 7, latin1(self.org.upper()), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(*rgb(GRAY))
        if self.place:
            self.set_font("Helvetica", "", 9)
            self.cell(0, 5, latin1(self.place), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0, 0, 0)
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 7, latin1(self.doc.title), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*rgb(BLUE))
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.set_line_width(0.2)
        self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(*rgb(GRAY))
        self.cell(0, 5, self.footer_text, align="L")
        self.set_x(self.l_margin)
        self.cell(0, 5, latin1(f"Página {self.page_no()} de {{nb}}"), align="R")

    def bottom_limit(self):
        return self.h - 18

    def table_header(self, columns, widths):
        self.set_font("Helvetica", "B", 8.5)
        self.set_fill_color(*rgb(BLUE))
        self.set_text_color(255, 255, 255)
        self.set_draw_color(*rgb("B7C4D1"))
        for column, w in zip(columns, widths):
            self.cell(w, 7, latin1(column.header), border=1, align="C", fill=True)
        self.ln()
        self.set_text_color(0, 0, 0)

    def fit(self, text, width):
        """Recorta el texto con '...' si no cabe en la celda."""
        text = latin1(text)
        if self.get_string_width(text) <= width - 2:
            return text
        while text and self.get_string_width(text + "...") > width - 2:
            text = text[:-1]
        return text + "..."

    def add_section(self, sheet):
        self.add_page()
        if sheet.heading:
            self.set_font("Helvetica", "B", 10)
            self.cell(0, 6, latin1(sheet.heading), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if sheet.info:
            self.set_font("Helvetica", "", 9)
            half = self.epw / 2
            for i, (label, value) in enumerate(sheet.info):
                if i % 2 == 0 and i:
                    self.ln(5)
                self.set_x(self.l_margin + (half if i % 2 else 0))
                self.set_font("Helvetica", "B", 9)
                label_text = latin1(f"{label}: ")
                self.cell(self.get_string_width(label_text) + 1, 5, label_text)
                self.set_font("Helvetica", "", 9)
                self.cell(half - self.get_string_width(label_text) - 2, 5, self.fit(value or "", half))
            self.ln(8)

        total_width = sum(c.width for c in sheet.columns)
        widths = [self.epw * c.width / total_width for c in sheet.columns]
        self.table_header(sheet.columns, widths)
        self.set_font("Helvetica", "", 8.5)

        for i, data in enumerate(sheet.rows):
            if self.get_y() + 6 > self.bottom_limit():
                self.add_page()
                self.table_header(sheet.columns, widths)
                self.set_font("Helvetica", "", 8.5)
            fill = i % 2 == 1
            self.set_fill_color(*rgb(ZEBRA))
            for column, w in zip(sheet.columns, widths):
                align = "R" if column.kind in NUMERIC_KINDS else (
                    "C" if column.kind in ("date", "datetime") else "L")
                text = self.fit(format_value(data.get(column.key), column.kind), w)
                self.cell(w, 6, text, border=1, align=align, fill=fill)
            self.ln()

        totals = column_totals(sheet)
        if sheet.rows and totals:
            self.set_font("Helvetica", "B", 8.5)
            self.set_fill_color(*rgb(LIGHT))
            for idx, (column, w) in enumerate(zip(sheet.columns, widths)):
                if idx == 0:
                    text = "TOTAL"
                elif column.key in totals:
                    text = format_value(totals[column.key], column.kind)
                else:
                    text = ""
                align = "R" if column.kind in NUMERIC_KINDS else "L"
                self.cell(w, 7, self.fit(text, w), border=1, align=align, fill=True)
            self.ln()
        elif not sheet.rows:
            self.set_font("Helvetica", "I", 8.5)
            self.cell(sum(widths), 7, "Sin registros.", border=1, align="C")
            self.ln()

        if sheet.note:
            self.ln(3)
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(*rgb(GRAY))
            self.multi_cell(0, 4, latin1(sheet.note))
            self.set_text_color(0, 0, 0)


def build_pdf(doc):
    pdf = ReportPDF(doc)
    for sheet in doc.sheets:
        pdf.add_section(sheet)
    return bytes(pdf.output())


# ---------- Respuestas HTTP ----------

def export_response(doc, fmt, filename):
    """Descarga el documento como 'xlsx' o 'pdf'. filename va sin extension."""
    if fmt == "pdf":
        return send_file(BytesIO(build_pdf(doc)), mimetype="application/pdf",
                         as_attachment=True, download_name=f"{filename}.pdf")
    return send_file(BytesIO(build_workbook(doc)), mimetype=XLSX_MIME,
                     as_attachment=True, download_name=f"{filename}.xlsx")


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
