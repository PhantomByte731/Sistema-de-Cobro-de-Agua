# Alcance v1 — Sistema de Cobro de Agua Potable

Proyecto de portafolio para GitHub (`PhantomByte731/Sistema-de-Cobro-de-Agua`).
**Todos los datos son ficticios.** No hay nombres, direcciones ni cobros reales de ninguna comunidad.

---

## 1. Problema que resuelve

Los comités de agua de comunidades pequeñas suelen llevar el cobro en libretas u hojas de cálculo:
lecturas perdidas, cálculos a mano, adeudos que nadie sabe cuánto suman y recibos escritos a mano.
Este sistema centraliza el padrón de tomas, las lecturas de medidor, el cálculo del cobro, los pagos,
los adeudos y los reportes mensuales.

## 2. Funciones incluidas (v1)

| Módulo | Qué hace |
|---|---|
| Padrón | Alta, edición y baja lógica de usuarios (titulares) y sus tomas de agua (número de toma, número de medidor, estado activa/suspendida). |
| Lecturas | Captura mensual de la lectura del medidor por toma. Valida que la lectura no sea menor a la anterior. |
| Cálculo de cobro | Al capturar la lectura se genera el cargo del mes con la fórmula de tarifa (sección 3). |
| Pagos | Registro de pagos totales o parciales, con folio consecutivo y fecha. |
| Adeudos | Saldo pendiente por toma (suma de cargos − pagos). Lista de tomas con adeudo. **Sin recargos.** |
| Recibo | Recibo HTML imprimible (o "Guardar como PDF" desde el navegador) por pago. |
| Reporte mensual | Por mes: m³ consumidos, total facturado, total cobrado, total pendiente y lista de morosos. |
| Acceso | Login con contraseña cifrada (hash) y 2 roles. |

**Fuera de alcance v1:** recargos, envío de recibos por correo/WhatsApp, pagos en línea, app móvil.

## 3. Fórmula de tarifa

```
consumo_m3 = lectura_actual − lectura_anterior

si consumo_m3 <= 10:   cobro = 50
si consumo_m3 >  10:   cobro = 50 + (consumo_m3 − 10) × 5
```

| Consumo | Cálculo | Cobro |
|---|---|---|
| 0 m³ | cuota base | $50 |
| 10 m³ | cuota base | $50 |
| 14 m³ | 50 + 4 × 5 | $70 |
| 25 m³ | 50 + 15 × 5 | $125 |

Los valores (cuota base $50, umbral 10 m³, $5 por m³ extra) se guardan en una tabla `tarifa`
y el administrador puede cambiarlos. Cada cargo guarda la tarifa con la que se calculó, para que
un cambio de tarifa no altere cobros anteriores.

## 4. Roles

| Rol | Puede |
|---|---|
| Administrador | Todo: tarifa, usuarios del sistema, padrón, lecturas, pagos, reportes. |
| Cajero | Capturar lecturas, registrar pagos, imprimir recibos, consultar adeudos y reportes. |

## 5. Stack y decisiones técnicas

| Decisión | Elección | Por qué |
|---|---|---|
| Backend | Python 3.12 + Flask | Ligero, fácil de explicar; las vistas y el SQL quedan visibles. |
| Plantillas | Jinja2 + HTML/CSS propio (sin frameworks CSS) | Demuestra HTML y CSS a mano. |
| Base de datos | MySQL 8 | Requisito; relaciones claras entre tomas, lecturas, cargos y pagos. |
| Acceso a datos | SQL escrito a mano con `PyMySQL` (consultas parametrizadas) | Lucir SQL real y prevenir inyección SQL sin esconderlo tras un ORM. |
| Contraseñas | Hash con `werkzeug.security` | Nunca se guardan en texto plano. |
| Configuración | Variables de entorno (`.env`, plantilla en `.env.example`) | Sin secretos en el repositorio. |
| Pruebas | `pytest` | Fórmula de tarifa, validación de lecturas, saldos y permisos por rol. |
| Contenedores | Docker + docker-compose (servicios `web` y `db`) | Levantar todo con un comando. |
| Datos de ejemplo | Script `seed` con nombres y tomas inventados | Probar y tomar capturas sin datos reales. |
| Idioma | Interfaz en español; código y commits en inglés | Estándar de la industria; la interfaz sirve al usuario final. |

## 6. Modelo de datos (borrador)

```
roles(id, name)
system_users(id, username, password_hash, role_id, active)
customers(id, full_name, phone, active)                 -- titulares (ficticios)
connections(id, customer_id, connection_number, meter_number, status)   -- tomas
tariffs(id, base_fee, base_m3, extra_m3_price, valid_from)
readings(id, connection_id, period YYYY-MM, value_m3, captured_by, captured_at)
charges(id, connection_id, reading_id, period, consumption_m3, amount, tariff_id)
payments(id, folio, connection_id, amount, paid_at, received_by)
```

Saldo de una toma = SUM(charges.amount) − SUM(payments.amount).

## 7. Estructura del repositorio

```
sistema-cobro-agua/
├── app/
│   ├── __init__.py          # create_app()
│   ├── db.py                # conexión a MySQL
│   ├── auth.py              # login, roles, decoradores
│   ├── billing.py           # fórmula de tarifa y saldos (lógica pura, testeable)
│   ├── routes/              # padrón, lecturas, pagos, reportes
│   ├── templates/           # Jinja (incluye recibo imprimible)
│   └── static/css/
├── db/
│   ├── schema.sql
│   └── seed.sql             # datos ficticios
├── tests/
├── docs/screenshots/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 8. Plan de commits (Conventional Commits)

1. `chore: initial project structure, .gitignore and .env.example`
2. `feat(db): add MySQL schema and fictitious seed data`
3. `feat(auth): add login with admin and cashier roles`
4. `feat(customers): manage customers and water connections`
5. `feat(billing): add tariff formula and meter readings`
6. `test(billing): cover tariff formula and reading validation`
7. `feat(payments): register payments and printable receipt`
8. `feat(reports): add balances and monthly report`
9. `build: add Dockerfile and docker-compose`
10. `docs: complete README with setup, screenshots and decisions`

## 9. Pendiente de confirmar

- Nombre del repo: `Sistema-de-Cobro-de-Agua`.
- Licencia: MIT (propuesta).
