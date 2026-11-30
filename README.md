# 💧 Sistema de Cobro de Agua Potable

Aplicación web para que un comité de agua comunitario lleve el **padrón de tomas, las lecturas de medidor, el cálculo del cobro, los pagos, los adeudos y los reportes mensuales**.

Hecho con **Python (Flask), MySQL, HTML y CSS**, y se levanta con **Docker Compose**.

> ⚠️ **Todos los datos de este repositorio son ficticios.** Ningún nombre, teléfono, lectura ni cobro corresponde a personas o comunidades reales.

---

## El problema

En muchas comunidades el cobro del agua se lleva en libretas u hojas de cálculo. Eso causa:

- lecturas que se pierden o se capturan dos veces,
- cálculos a mano con errores,
- nadie sabe con certeza cuánto debe cada toma ni desde qué mes,
- recibos escritos a mano y sin folio,
- un corte de caja mensual que lleva horas.

Este sistema reúne todo eso en un solo lugar, con reglas claras y un historial que no se pierde.

## Funciones

| Módulo | Qué hace |
|---|---|
| **Padrón** | Titulares y sus tomas de agua (número de toma, medidor, lectura inicial). Baja lógica y suspensión de tomas. |
| **Lecturas** | Captura mensual por toma, con una lista de las tomas que faltan por leer. Valida que la lectura no baje y que no se repita el mes. |
| **Cálculo de cobro** | El cargo se genera solo al guardar la lectura, con la tarifa vigente. |
| **Pagos** | Pagos totales o parciales con folio consecutivo. No permite pagar más que el adeudo. |
| **Adeudos** | Saldo por toma, cuántos meses debe y desde cuándo. |
| **Recibo** | Recibo imprimible (o "Guardar como PDF" desde el navegador). |
| **Reporte mensual** | m³ facturados, total facturado, total cobrado, pendiente del mes y lista de morosos. |
| **Exportar a Excel** | Para la contabilidad: reporte mensual (resumen, cargos, pagos y morosos), adeudos, y corte de caja por rango de fechas (cada pago, total por día y total por cajero). Los totales usan fórmulas `=SUM()`. |
| **Administración** | Cambio de tarifa con historial, y alta y baja de usuarios del sistema. |

### Fórmula de tarifa

```
consumo = lectura_actual − lectura_anterior

consumo ≤ 10 m³  →  $50
consumo > 10 m³  →  $50 + (consumo − 10) × $5
```

| Consumo | Cobro |
|---|---|
| 7 m³ | $50 |
| 10 m³ | $50 |
| 14 m³ | $70 |
| 25 m³ | $125 |

El administrador puede cambiar los tres valores (cuota base, m³ incluidos y precio por m³ extra).

### Roles

| Rol | Permisos |
|---|---|
| **admin** | Todo: tarifa, usuarios del sistema, altas y cambios en el padrón, lecturas, pagos y reportes. |
| **cajero** | Capturar lecturas, cobrar, imprimir recibos, ver el padrón, los adeudos y los reportes. |

## Capturas

Tomadas de la app corriendo en Docker con los datos de ejemplo.

**Inicio**

![Inicio](docs/screenshots/dashboard.png)

**Lecturas del mes**

![Lecturas](docs/screenshots/lecturas.png)

**Adeudos**

![Adeudos](docs/screenshots/adeudos.png)

| Registrar pago | Recibo imprimible |
|---|---|
| ![Pago](docs/screenshots/pago.png) | ![Recibo](docs/screenshots/recibo.png) |

## Cómo correrlo

### Opción 1: Docker (recomendada)

Requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/), o Docker Engine con Compose (en Linux o en WSL 2; así se probó este proyecto).

```bash
git clone https://github.com/PhantomByte731/sistema-cobro-agua.git
cd sistema-cobro-agua
cp .env.example .env        # en PowerShell: Copy-Item .env.example .env
# Edita .env y cambia las contraseñas y la SECRET_KEY
docker compose up -d --build
```

Abre <http://localhost:8000>. La primera vez, MySQL carga el esquema y los datos de ejemplo; tarda unos 30 segundos.

**Usuarios de demostración** (vienen en `db/seed.sql`):

| Usuario | Contraseña | Rol |
|---|---|---|
| `admin` | `Admin123!` | admin |
| `cajero` | `Cajero123!` | cajero |

Para empezar de cero (borra la base de datos): `docker compose down -v`.

### Opción 2: Local sin Docker

Requisitos: Python 3.12 o más reciente y MySQL 8.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # ajusta DB_HOST, DB_USER, DB_PASSWORD

mysql -u root -p -e "CREATE DATABASE agua_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p agua_db < db/schema.sql
mysql -u root -p agua_db < db/seed.sql

flask --app app run --debug
```

## Pruebas

```bash
python -m pytest
```

- **Pruebas unitarias** (no necesitan MySQL): la fórmula de tarifa con casos límite (10 y 11 m³), las lecturas fuera de orden, cómo se reparten los pagos entre meses, los montos inválidos (negativos, texto, `NaN`, sobrepago), las validaciones de formularios, el login, los permisos por rol, la protección CSRF y los archivos de Excel (formatos, fórmulas de totales, inyección de fórmulas y rangos de fechas).
- **Prueba de punta a punta** con MySQL real (opcional): crea una base temporal `agua_test`, carga el esquema y los datos de ejemplo, abre todas las páginas, descarga los tres Excel y compara sus montos con la base de datos, captura una lectura y registra pagos.

  ```powershell
  docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
  $env:RUN_DB_TESTS="1"; $env:TEST_DB_ROOT_PASSWORD="<MYSQL_ROOT_PASSWORD de tu .env>"
  python -m pytest tests/test_integration_mysql.py -v
  ```

## Decisiones técnicas

| Decisión | Por qué |
|---|---|
| **Flask + Jinja** en lugar de Django | Es ligero y deja a la vista las rutas, el SQL y las plantillas, sin "magia". |
| **SQL escrito a mano** con PyMySQL, sin ORM | Para mostrar SQL real (JOIN, subconsultas, una vista, `FOR UPDATE`). Todas las consultas usan parámetros, así que no hay inyección SQL. |
| **Lógica de negocio pura** en `app/billing.py` | La fórmula, las validaciones y el reparto de pagos no dependen de Flask ni de MySQL, así que se prueban rápido y sin base de datos. |
| **Una tabla de tarifas con historial** | Cambiar la tarifa no altera los cobros pasados: cada cargo guarda la tarifa con la que se calculó. |
| **La lectura y su cargo se guardan en una transacción** | O se guardan los dos, o ninguno. `UNIQUE(connection_id, period)` impide duplicar un mes. |
| **Pagos FIFO** | Un pago se aplica primero al mes más antiguo, que es como funciona el cobro en la práctica. Así se sabe exactamente qué meses se deben. |
| **Bloqueo de fila al cobrar** (`SELECT … FOR UPDATE`) | Si dos cajeros cobran la misma toma al mismo tiempo, no se puede pagar de más. |
| **Vista `connection_balances`** | El saldo se calcula en un solo lugar y no se guarda duplicado. |
| **Baja lógica** de titulares y tomas | Se conserva el historial de cobros. |
| **Login obligatorio por defecto** y `@role_required` | Las páginas nuevas nacen protegidas; las acciones de admin se marcan explícitamente. |
| **Contraseñas con hash** (Werkzeug), **token CSRF** en cada formulario y sesión nueva en cada login | Prácticas básicas de seguridad web. |
| **Configuración por variables de entorno** | No hay secretos en el repositorio; `.env.example` sirve de plantilla. |
| **Docker Compose con healthcheck** | La app espera a que MySQL termine de cargar los datos. MySQL no publica su puerto, y la app corre con gunicorn y un usuario sin privilegios. |
| **Excel con openpyxl**, hojas descritas como datos (`app/exports.py`) | Cada reporte solo dice qué columnas lleva. El formato (moneda, fechas, filtros, encabezado fijo) y los totales con `=SUM()` se aplican en un solo lugar. El texto siempre se guarda como texto, para que un nombre que empiece con `=` no se convierta en fórmula (inyección de fórmulas). |
| **CSS propio**, sin frameworks | Para practicar HTML y CSS a mano, con estilos especiales para impresión del recibo y los reportes. |
| **Interfaz en español; código y commits en inglés** | Los usuarios finales hablan español; el código sigue la convención de la industria. |

## Modelo de datos

```
roles ──< system_users
customers ──< connections ──< readings ──1 charges >── tariffs
                         └──< payments >── system_users
vista: connection_balances (total cargado, total pagado, saldo por toma)
```

El detalle está en [`db/schema.sql`](db/schema.sql).

## Estructura

```
├── app/
│   ├── __init__.py      # create_app(), menú por rol, manejo de errores
│   ├── db.py            # conexión y helpers de SQL parametrizado
│   ├── security.py      # tokens CSRF
│   ├── auth.py          # login, logout, role_required
│   ├── billing.py       # reglas de negocio puras (tarifa, consumo, adeudos)
│   ├── main.py          # inicio con indicadores
│   ├── customers.py     # padrón: titulares y tomas
│   ├── readings.py      # lecturas y generación de cargos
│   ├── payments.py      # pagos y recibos
│   ├── reports.py       # adeudos, reporte mensual y corte de caja (pantalla y Excel)
│   ├── exports.py       # generación de archivos .xlsx
│   ├── admin.py         # tarifa y usuarios
│   ├── templates/
│   └── static/css/
├── db/                  # schema.sql y seed.sql (ficticio)
├── tests/
├── docs/                # alcance y capturas
├── Dockerfile
├── docker-compose.yml
└── docker-compose.dev.yml
```

## Próximas mejoras

- Recargos configurables por mes vencido.
- Integración continua con GitHub Actions (pruebas con un servicio MySQL).
- Paginación del padrón y del historial de pagos.

## Origen

Durante mi servicio social desarrollé un sistema de este tipo para una presidencia de comunidad. Este repositorio es una **reimplementación desde cero, hecha para mi portafolio**, con datos de ejemplo inventados.

## Licencia

[MIT](LICENSE)
