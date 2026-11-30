"""Servidor de producción para Windows (waitress).

En Windows se ejecuta con pythonw.exe (sin ventana) desde una tarea programada
que arranca junto con la PC (docs/instalacion-windows.md). En Docker se usa gunicorn.

    python serve.py
"""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")

from waitress import serve  # noqa: E402

from app import create_app  # noqa: E402


def main():
    log_dir = Path(os.environ.get("LOG_DIR", HERE / "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_dir / "servidor.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    host = os.environ.get("APP_HOST", "0.0.0.0")
    port = int(os.environ.get("APP_PORT", "8000"))
    logging.info("Iniciando Cobro de Agua en %s:%s", host, port)
    serve(create_app(), host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
