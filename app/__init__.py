"""Sistema de cobro de agua potable: fábrica de la aplicación Flask."""
import os
from decimal import Decimal

from dotenv import load_dotenv
from flask import Flask, g, render_template, request

from . import cli, db, security

# Menu principal: (endpoint, etiqueta, rol requerido o None para todos).
# Solo se muestran las entradas cuyo blueprint esta registrado y que el rol puede ver.
NAV = [
    ("main.dashboard", "Inicio", None),
    ("customers.list_customers", "Padrón", None),
    ("readings.index", "Lecturas", None),
    ("payments.index", "Pagos", None),
    ("reports.debts", "Adeudos", None),
    ("reports.monthly", "Reporte mensual", None),
    ("admin.tariff", "Tarifa", "admin"),
    ("admin.users", "Usuarios", "admin"),
]


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DB_HOST=os.environ.get("DB_HOST", "localhost"),
        DB_PORT=int(os.environ.get("DB_PORT", "3306")),
        DB_NAME=os.environ.get("DB_NAME", "agua_db"),
        DB_USER=os.environ.get("DB_USER", "agua_app"),
        DB_PASSWORD=os.environ.get("DB_PASSWORD", ""),
        # Encabezado de recibos, tarjetas y reportes
        COMMITTEE_NAME=os.environ.get("COMMITTEE_NAME", "Comisión de Agua Potable"),
        COMMITTEE_PLACE=os.environ.get("COMMITTEE_PLACE", "Localidad de Ejemplo"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    security.init_app(app)
    cli.init_app(app)

    from . import admin, auth, cards, customers, main, payments, readings, reports
    app.register_blueprint(admin.bp)
    app.register_blueprint(cards.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(customers.bp)
    app.register_blueprint(readings.bp)
    app.register_blueprint(payments.bp)
    app.register_blueprint(reports.bp)

    app.add_template_filter(format_money, "money")

    @app.context_processor
    def inject_nav():
        user = g.get("user")
        items = []
        if user:
            for endpoint, label, role in NAV:
                if endpoint in app.view_functions and role in (None, user["role"]):
                    items.append((endpoint, label))
        return {"nav_items": items, "nav_active": active_nav(items)}

    def active_nav(items):
        """Entrada del menu a resaltar: la ruta exacta o, si no esta en el menu,
        la primera del mismo modulo (p. ej. el detalle de una toma -> Padron)."""
        current = request.endpoint or ""
        endpoints = [e for e, _ in items]
        if current in endpoints:
            return current
        blueprint = current.split(".")[0]
        return next((e for e in endpoints if e.split(".")[0] == blueprint), None)

    @app.errorhandler(400)
    def bad_request(_e):
        return render_template("error.html", code=400,
                               message="Solicitud inválida. Recarga la página e intenta de nuevo."), 400

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("error.html", code=403,
                               message="No tienes permiso para ver esta página."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", code=404,
                               message="La página que buscas no existe."), 404

    return app


def format_money(value):
    """Formatea una cantidad como moneda: 1234.5 -> $1,234.50"""
    return f"${Decimal(value or 0):,.2f}"
