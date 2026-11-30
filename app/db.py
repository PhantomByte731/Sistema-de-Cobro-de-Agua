"""Acceso a MySQL con SQL escrito a mano.

Todas las consultas usan parametros (%s) para evitar inyeccion SQL.
Se abre una conexion por petición y se cierra al terminar.
"""
import pymysql
from flask import current_app, g


def get_db():
    if "db" not in g:
        cfg = current_app.config
        g.db = pymysql.connect(
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, params=(), one=False):
    """Ejecuta un SELECT y devuelve una lista de dicts (o uno solo con one=True)."""
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, params=()):
    """Ejecuta INSERT/UPDATE/DELETE y devuelve el id insertado. Requiere commit()."""
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def commit():
    get_db().commit()


def rollback():
    get_db().rollback()


def init_app(app):
    app.teardown_appcontext(close_db)
