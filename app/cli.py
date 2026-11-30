"""Comandos de consola. El primer administrador se crea con (docs/instalacion-windows.md, paso 7):

    flask --app app create-admin --username admin --full-name "Nombre"

La contraseña se toma de la variable ADMIN_PASSWORD o se pide en pantalla.
"""
import os

import click
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from .admin import validate_new_user
from .db import commit, execute


@click.command("create-admin")
@click.option("--username", default="admin", show_default=True)
@click.option("--full-name", default="Administrador", show_default=True)
@with_appcontext
def create_admin(username, full_name):
    """Crea el usuario administrador, o le cambia la contraseña si ya existe."""
    password = os.environ.get("ADMIN_PASSWORD") or click.prompt(
        "Contraseña", hide_input=True, confirmation_prompt=True)
    data, errors = validate_new_user({"username": username, "full_name": full_name,
                                      "role": "admin", "password": password})
    if errors:
        raise click.ClickException(" ".join(errors))
    execute(
        """INSERT INTO system_users (username, full_name, password_hash, role_id, active)
           SELECT %s, %s, %s, id, TRUE FROM roles WHERE name = 'admin'
           ON DUPLICATE KEY UPDATE full_name = VALUES(full_name),
                                   password_hash = VALUES(password_hash),
                                   role_id = VALUES(role_id), active = TRUE""",
        (data["username"], data["full_name"], generate_password_hash(data["password"])),
    )
    commit()
    click.echo(f"Administrador '{data['username']}' listo.")


def init_app(app):
    app.cli.add_command(create_admin)
