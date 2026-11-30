# Instalación en Windows (uso real, sin internet)

Docker sirve para desarrollo y para probar el proyecto. En la PC de una presidencia o comisión conviene una **instalación nativa**:

- arranca sola con Windows;
- no muestra ventanas que alguien pueda cerrar;
- funciona **sin internet**: el navegador se conecta a la misma PC (`localhost`).

## Qué instala

| Pieza | Cómo queda |
|---|---|
| **MySQL 8.4** (ZIP oficial de Oracle) | Servicio de Windows `CobroAguaMySQL`. Arranca solo y escucha **solo en 127.0.0.1**. |
| **Python 3.12** (instalador oficial) | Para todos los usuarios. La app corre en un entorno propio (`venv`). |
| **La app** con `waitress` | Tarea programada "al iniciar Windows", como `SYSTEM` y sin ventana. Si se cae, se reinicia cada minuto. |
| **Respaldo diario** | Tarea a las 21:00. Si la PC estaba apagada, se hace al encenderla. Guarda 30 copias y, opcionalmente, una copia en USB o Google Drive. |
| **Ícono "Cobro de Agua"** | En el escritorio de todos los usuarios. |
| **Red local** (opcional) | Regla de firewall solo para redes privadas, para que otra PC de la oficina use el sistema. |

Todo queda en `C:\CobroAgua`, con permisos solo para Administradores y SYSTEM:

```
C:\CobroAgua\
├── sistema\     código de la app y su .env
├── venv\        Python con las librerías
├── mysql\       programa de MySQL
├── datos\       base de datos
├── config\      my.ini y contraseñas de MySQL
├── respaldos\   agua_db_AAAA-MM-DD_HHMMSS_diario.zip
├── logs\        servidor.log, mysql-error.log, respaldos.log
└── scripts\     respaldo y restauración (los usan las tareas programadas)
```

## Por qué no es un `.exe`

Windows 11 trae el **Control Inteligente de Aplicaciones**, que bloquea programas sin firma digital. Un `setup.exe` propio, hecho con PyInstaller o Inno Setup, quedaría bloqueado sin opción de "ejecutar de todas formas", y firmarlo cuesta cientos de dólares al año.

Por eso el instalador **solo ejecuta programas firmados**:
- Python, firmado por la Python Software Foundation;
- MySQL, firmado por Oracle;
- Visual C++, firmado por Microsoft.

Los scripts **verifican esas firmas** antes de usarlos. El código del sistema son archivos `.py` que ejecuta el `python.exe` firmado. Los `.bat` llaman a PowerShell con `-ExecutionPolicy Bypass` solo para ese proceso; no cambian la configuración de seguridad de Windows.

## Pasos

### 1. En tu PC, con internet y una sola vez

```powershell
instalador\preparar_usb.bat
```

Descarga en `instalador\programas\` los instaladores oficiales (unos 300 MB) y en `instalador\paquetes\` las librerías de Python. Después copia **toda la carpeta del proyecto** a una USB.

### 2. En la PC de la presidencia

1. Copia la carpeta de la USB al disco.
2. Clic derecho en `instalador\instalar.bat` → **Ejecutar como administrador**.
3. Contesta:
   - nombre de la comisión y localidad (salen en recibos y reportes);
   - usuario y contraseña del administrador;
   - si otras PCs de la oficina usarán el sistema;
   - carpeta extra para copiar respaldos, por ejemplo `E:\RespaldosAgua` en una USB o una carpeta de Google Drive para escritorio.
4. Al terminar, abre el ícono **Cobro de Agua** del escritorio.

La contraseña de `root` de MySQL se genera al azar y queda en `C:\CobroAgua\config\root.cnf`. Guárdala en un lugar seguro.

### Para probar antes de usarlo en serio

Desde una terminal abierta como administrador:

```powershell
instalador\instalar.bat -Demo
```

Carga los datos de ejemplo ficticios. Después desinstala con `desinstalar.bat` y borra los datos antes de instalar de verdad.

## Operación diaria

| Momento | Qué pasa |
|---|---|
| Al prender la PC | MySQL y el sistema arrancan solos. El cajero abre el ícono. |
| Durante el día | Captura de lecturas, cobros, recibos y tarjetas. |
| Al cerrar caja | Pagos → Corte de caja → PDF, y se compara con el efectivo. |
| 21:00 | Respaldo automático, con copia en la USB si está conectada. |
| Cada mes | Probar `restaurar.bat` con un respaldo reciente en otra PC o en una prueba con `-Demo`. |

## Mantenimiento

| Tarea | Cómo |
|---|---|
| Respaldo inmediato | `respaldar_ahora.bat` |
| Volver a un respaldo | `restaurar.bat`: muestra la lista, pide escribir `RESTAURAR` y antes guarda un respaldo de lo actual. |
| Nueva versión | Copia la carpeta nueva y corre `actualizar.bat`: respalda, cambia el código, aplica `db\migrations\*.sql` pendientes y arranca. No borra datos. |
| Quitar el sistema | `desinstalar.bat`: deja un respaldo final en el escritorio y conserva `C:\CobroAgua` salvo que se pida borrarla. |
| Si no abre | Revisa `C:\CobroAgua\logs\servidor.log` y `mysql-error.log`. Para reiniciarlo sin reiniciar la PC: Programador de tareas → `CobroAgua` → `Servidor` → Ejecutar. |

## Seguridad

- MySQL solo acepta conexiones de la misma PC (`bind-address=127.0.0.1`).
- La app usa un usuario de MySQL con permisos solo sobre `agua_db`, no `root`.
- Las contraseñas se generan al azar y solo Administradores y SYSTEM pueden leerlas.
- Si se habilita la red local, el puerto se abre solo en redes **privadas**, nunca en públicas.
