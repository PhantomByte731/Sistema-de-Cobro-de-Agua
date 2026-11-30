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
| **Tarjeta anual** | La versión digital de la tarjeta de control de papel que usan las comisiones de agua. Por toma y por año muestra, de enero a diciembre: lectura, consumo, importe, recargos, fecha de pago, quién recibió y estado. |
| **Reporte mensual** | m³ facturados, total facturado, total cobrado, pendiente del mes y lista de morosos. |
| **Exportar a Excel y PDF** | Tarjeta anual, reporte mensual (resumen, lecturas, pagos y morosos), adeudos, y corte de caja por rango de fechas (cada pago, total por día y total por cajero). Con encabezado de la comisión, tablas con totales y pie con fecha, usuario y número de página. |
| **Administración** | Cambio de tarifa con historial, y alta y baja de usuarios del sistema. |

### Fórmula de tarifa (escalonada)

La fórmula sale de una tarjeta de control real de una comisión de agua: cuadra con los 12 meses anotados en ella. En este repositorio solo se usa la regla de cobro; ningún dato de esa tarjeta.

```
consumo = lectura_actual − lectura_anterior

 0 a 10 m³   →  cuota mínima de $50
11 a 30 m³   →  $5 por m³
31 a 40 m³   →  $6 por m³
41 a 50 m³   →  $7 por m³
...             el precio sube $1 cada 10 m³, sin límite
```

| Consumo | Cálculo | Cobro |
|---|---|---|
| 8 m³ | cuota mínima | $50 |
| 16 m³ | 50 + 6×5 | $80 |
| 43 m³ | 50 + 20×5 + 10×6 + 3×7 | $231 |
| 74 m³ | 50 + 20×5 + 10×6 + 10×7 + 10×8 + 10×9 + 4×10 | $490 |
| 82 m³ | … + 10×10 + 2×11 | $572 |

El administrador puede cambiar todos los valores: cuota mínima, m³ incluidos, precio inicial, desde qué m³ empieza a subir, cada cuántos m³ sube y cuánto sube.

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

**Tarjeta anual de una toma** (también se descarga en Excel y PDF)

![Tarjeta anual](docs/screenshots/tarjeta.png)

**Adeudos**

![Adeudos](docs/screenshots/adeudos.png)

**Tarifa escalonada**

![Tarifa](docs/screenshots/tarifa.png)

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

Para empezar de cero, o después de actualizar el repositorio si cambió `db/schema.sql` (esto borra la base de datos): `docker compose down -v`.

El nombre de la comisión y la localidad que salen en recibos, tarjetas y reportes se configuran en `.env` con `COMMITTEE_NAME` y `COMMITTEE_PLACE`.

### Opción 2: Instalación real en Windows (sin internet)

Para usarlo en una presidencia o comisión hay un instalador en [`instalador/`](instalador/). Instala:
- MySQL 8.4 como servicio de Windows, escuchando solo en la misma PC;
- la app como tarea que arranca con Windows y no muestra ventana;
- un respaldo diario automático con copia opcional en USB;
- un ícono en el escritorio.

Solo usa instaladores oficiales firmados y verifica sus firmas, para que el Control Inteligente de Aplicaciones de Windows 11 no tenga motivo para bloquearlo. También incluye scripts para restaurar, actualizar y desinstalar.

Guía completa: [docs/instalacion-windows.md](docs/instalacion-windows.md).

### Opción 3: Local para desarrollo, sin Docker

Requisitos: Python 3.12 o más reciente y MySQL 8.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # ajusta DB_HOST, DB_USER, DB_PASSWORD

mysql -u root -p -e "CREATE DATABASE agua_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p agua_db < db/schema.sql
mysql -u root -p agua_db < db/base.sql      # roles y tarifa
mysql -u root -p agua_db < db/seed.sql      # datos de ejemplo (opcional)

flask --app app run --debug
```

## Pruebas

```bash
python -m pytest
```

- **Pruebas unitarias** (no necesitan MySQL):
  - la tarifa escalonada contra los 10 importes de la tarjeta de papel, y en cada cambio de rango (10/11, 30/31, 40/41, 90/91 m³);
  - el desglose por rangos y la fecha en que quedó pagado cada mes;
  - las lecturas fuera de orden y los montos inválidos (negativos, texto, `NaN`, sobrepago);
  - las validaciones de formularios, el login, los permisos por rol y la protección CSRF;
  - el Excel y el PDF: encabezado, formatos, fórmulas de totales, inyección de fórmulas, varias páginas y rangos de fechas.
- **Prueba de punta a punta** con MySQL real (opcional). Crea una base temporal `agua_test` y carga el esquema y los datos de ejemplo. Luego:
  - verifica que todos los cargos del seed sigan la tarifa;
  - abre todas las páginas;
  - descarga los 4 reportes en Excel y en PDF;
  - compara los montos del reporte mensual y de la tarjeta con la base de datos;
  - captura una lectura y registra pagos.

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
| **Dos formas de desplegar** | Docker para desarrollo y demostración. Instalación nativa en Windows para uso real: en una presidencia la PC suele ser modesta, no tener internet estable y no tener a nadie que sepa reparar Docker. Ahí MySQL corre como servicio y la app con `waitress`, sin internet y con respaldos automáticos. |
| **Docker Compose con healthcheck** | La app espera a que MySQL termine de cargar los datos. MySQL no publica su puerto, y la app corre con gunicorn y un usuario sin privilegios. |
| **Tarifa escalonada como parámetros**, no como tabla de rangos | Seis valores reproducen exactamente la tarjeta de la comisión y siguen funcionando arriba de 90 m³ sin capturar rangos a mano. `charge_breakdown()` devuelve el desglose por rango, y la vista previa en el navegador usa la misma regla. |
| **Fecha de pago por mes** con reparto FIFO (`allocate_payments`) | La tarjeta de papel anota en qué fecha se pagó cada mes. El sistema la obtiene aplicando los pagos, en orden, a los meses más antiguos; así cuadran los abonos parciales y los pagos de varios meses juntos. |
| **Un solo diseño para Excel y PDF** (`app/exports.py`) | Cada reporte se describe una vez como datos (documento → hojas → columnas). `openpyxl` y `fpdf2` lo convierten con el mismo encabezado institucional, bloque de datos, tabla con totales y pie con fecha, usuario y página. El Excel queda listo para imprimir (tamaño carta, ajustado al ancho, encabezado repetido) y sus totales usan `=SUM()`. El texto siempre se guarda como texto, para que un nombre que empiece con `=` no se convierta en fórmula (inyección de fórmulas). |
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
│   ├── cards.py         # tarjeta anual por toma (pantalla, Excel y PDF)
│   ├── ledger.py        # estado de cuenta: qué se pagó cada mes y cuándo
│   ├── reports.py       # adeudos, reporte mensual y corte de caja (pantalla, Excel y PDF)
│   ├── exports.py       # diseño común de los archivos .xlsx y .pdf
│   ├── admin.py         # tarifa y usuarios
│   ├── templates/
│   └── static/css/
├── db/                  # schema.sql, base.sql (roles y tarifa) y seed.sql (ficticio)
├── instalador/          # instalación nativa en Windows: .bat + scripts de PowerShell
├── serve.py             # servidor waitress para Windows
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
