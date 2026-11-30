# Instalación en Windows (uso real)

Guía para instalar el sistema en la PC de una presidencia o comisión de agua. **No necesita internet para funcionar**: el navegador se conecta a la misma PC (`localhost`). Solo se necesita internet para descargar los programas la primera vez.

## Qué hay que instalar

| Programa | Versión | Dónde se descarga | Para qué |
|---|---|---|---|
| **Python** | 3.12 | [python.org/downloads/windows](https://www.python.org/downloads/windows/) → "Windows installer (64-bit)" | Ejecuta el sistema |
| **MySQL Server** | 8.4 LTS | [dev.mysql.com/downloads/mysql](https://dev.mysql.com/downloads/mysql/) → versión 8.4 → "Windows (x86, 64-bit), MSI Installer" | Base de datos |
| **El sistema** | — | En GitHub: botón **Code → Download ZIP** | — |
| MySQL Workbench (opcional) | 8.0 | [dev.mysql.com/downloads/workbench](https://dev.mysql.com/downloads/workbench/) | Ver los datos con una interfaz gráfica |

Son instaladores oficiales con firma digital, por lo que el Control Inteligente de Aplicaciones de Windows 11 normalmente los permite.

## Pasos

### 1. Instalar Python 3.12

1. Ejecuta el instalador.
2. Marca **"Add python.exe to PATH"** y da clic en **Install Now**.
3. Para comprobarlo, abre PowerShell y escribe:

   ```powershell
   py -3.12 --version
   ```

### 2. Instalar MySQL 8.4

1. Ejecuta el instalador MSI con la opción **Typical**.
2. Al terminar se abre **MySQL Configurator**. Deja estas opciones:
   - Puerto: **3306**.
   - Contraseña de `root`: elige una segura y **guárdala en un lugar seguro**.
   - Marca **"Configure MySQL Server as a Windows Service"** y **"Start the MySQL Server at System Startup"**.
3. Da clic en **Execute** y luego en **Finish**.

Así MySQL arranca solo cada vez que se prende la PC.

### 3. Copiar el sistema

Descomprime el ZIP de GitHub y renombra la carpeta para que quede en:

```
C:\CobroAgua
```

Adentro deben verse las carpetas `app`, `db` y `docs`, y el archivo `serve.py`.

### 4. Crear la base de datos

1. Abre **MySQL 8.4 Command Line Client** desde el menú Inicio y escribe la contraseña de `root`.
2. Copia y pega esto, cambiando `UNA-CONTRASEÑA-SEGURA`:

```sql
CREATE DATABASE agua_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'agua_app'@'localhost' IDENTIFIED BY 'UNA-CONTRASEÑA-SEGURA';
GRANT ALL PRIVILEGES ON agua_db.* TO 'agua_app'@'localhost';
USE agua_db;
SOURCE C:/CobroAgua/db/schema.sql;
SOURCE C:/CobroAgua/db/base.sql;
```

`base.sql` carga los roles y la tarifa de la comisión. **No cargues `seed.sql`** en una instalación real: son datos de ejemplo.

### 5. Instalar las librerías de Python

Abre PowerShell y ejecuta:

```powershell
cd C:\CobroAgua
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

### 6. Configurar

1. Copia `.env.example` como `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Ábrelo con el Bloc de notas (`notepad .env`) y cambia:

   | Variable | Valor |
   |---|---|
   | `SECRET_KEY` | Una clave al azar. Se genera con `.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"`. |
   | `COMMITTEE_NAME` / `COMMITTEE_PLACE` | Nombre de la comisión y localidad (salen en recibos y reportes). |
   | `DB_HOST` | `localhost` |
   | `DB_PASSWORD` | La contraseña de `agua_app` del paso 4. |
   | `APP_HOST` | `127.0.0.1` si solo se usa en esta PC; `0.0.0.0` si otras PCs de la oficina también lo usarán. |

### 7. Crear el usuario administrador y probar

```powershell
.venv\Scripts\python -m flask --app app create-admin --username admin --full-name "Tu nombre"
.venv\Scripts\python serve.py
```

1. Abre <http://localhost:8000> en el navegador e inicia sesión.
2. Desde **Usuarios** crea las cuentas de los cajeros.
3. Para detener la prueba, presiona `Ctrl + C` en PowerShell.

### 8. Que arranque solo con Windows

Así no hay ninguna ventana que alguien pueda cerrar por error. Abre **PowerShell como administrador** y ejecuta:

```powershell
$accion   = New-ScheduledTaskAction -Execute "C:\CobroAgua\.venv\Scripts\pythonw.exe" -Argument "C:\CobroAgua\serve.py" -WorkingDirectory "C:\CobroAgua"
$opciones = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable
Register-ScheduledTask -TaskName "Cobro de Agua" -Action $accion -Trigger (New-ScheduledTaskTrigger -AtStartup) -Settings $opciones -User "SYSTEM" -RunLevel Highest
Start-ScheduledTask -TaskName "Cobro de Agua"
```

- `pythonw.exe` corre sin ventana.
- `-ExecutionTimeLimit 0` evita que Windows lo detenga a los 3 días.
- Si el sistema falla, se reinicia cada minuto.

Para el acceso directo: en el escritorio, clic derecho → **Nuevo → Acceso directo** → escribe `http://localhost:8000` → nómbralo **Cobro de Agua**.

**Si otras PCs de la oficina lo usarán:** pusiste `APP_HOST=0.0.0.0`; ahora permite el puerto en el firewall, solo para redes privadas. En PowerShell como administrador:

```powershell
New-NetFirewallRule -DisplayName "Cobro de Agua" -Direction Inbound -Protocol TCP -LocalPort 8000 -Profile Private -Action Allow
```

Desde las otras PCs se entra con `http://IP-DE-ESTA-PC:8000`. La IP se ve con `ipconfig`.

### 9. Respaldo diario automático (muy recomendado)

1. Crea el archivo `C:\CobroAgua\respaldo.cnf` con la contraseña de `agua_app`:

   ```ini
   [client]
   user=agua_app
   password=UNA-CONTRASEÑA-SEGURA
   host=localhost
   ```

2. Programa el respaldo todos los días a las 21:00. Si la PC estaba apagada a esa hora, se hace al encenderla. En PowerShell como administrador:

   ```powershell
   $accion   = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File C:\CobroAgua\scripts\respaldo.ps1"
   $opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable
   Register-ScheduledTask -TaskName "Cobro de Agua - Respaldo" -Action $accion -Trigger (New-ScheduledTaskTrigger -Daily -At "21:00") -Settings $opciones -User "SYSTEM" -RunLevel Highest
   Start-ScheduledTask -TaskName "Cobro de Agua - Respaldo"
   ```

3. Revisa que aparezca un archivo `agua_db_...sql` en `C:\CobroAgua\respaldos`. Se guardan 30 días.
4. Cada semana copia esa carpeta a una USB o a Google Drive. Si la PC se daña, es lo único que salva los datos.

**Para restaurar un respaldo**, en la consola **cmd** (no PowerShell):

```bat
"C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" -u root -p agua_db < C:\CobroAgua\respaldos\agua_db_2026-11-30_2100.sql
```

## Actualizar a una versión nueva

1. Haz un respaldo (paso 9).
2. Detén el sistema:

   ```powershell
   Stop-ScheduledTask -TaskName "Cobro de Agua"
   ```

3. Reemplaza las carpetas `app` y `db` y el archivo `serve.py` con los de la versión nueva. **No borres `.env` ni `respaldo.cnf`.**
4. Actualiza las librerías:

   ```powershell
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

5. Arranca de nuevo:

   ```powershell
   Start-ScheduledTask -TaskName "Cobro de Agua"
   ```

## Si algo falla

| Problema | Qué revisar |
|---|---|
| La página no abre | En PowerShell (dentro de `C:\CobroAgua`) corre `.venv\Scripts\python serve.py` para ver el error en pantalla. |
| "Can't connect to MySQL" | Servicios de Windows (`services.msc`) → que **MySQL84** esté "En ejecución". |
| "Access denied" | Que `DB_PASSWORD` en `.env` sea la de `agua_app`. |
| "Una directiva de Control de aplicaciones bloqueó este archivo" | Es el Control Inteligente de Aplicaciones de Windows 11, que bloquea librerías de Python compiladas sin firma (ya se vio con `lxml`). Revisa en Seguridad de Windows → Historial de protección qué archivo fue. Este sistema no usa `lxml`; si el bloqueo es de otra librería, avísalo en un *issue* del repositorio. |
| Otras PCs no entran | `APP_HOST=0.0.0.0`, la regla de firewall y que la red de Windows esté marcada como **Privada**. |
