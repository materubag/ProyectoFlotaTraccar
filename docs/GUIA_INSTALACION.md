# Guía de instalación y pruebas

Sistema de monitoreo de rutas: Odoo 16, Traccar 6.16, PostgreSQL 15 y Grafana en Docker.

- [A. Instalación local](#a-instalación-local-windows)
- [B. Instalación en un servidor](#b-instalación-en-un-servidor-linux)
- [C. Configuración inicial (ambos casos)](#c-configuración-inicial-ambos-casos)
- [D. Actualizar una instalación existente](#d-actualizar-una-instalación-existente)
- [E. Pruebas](#e-pruebas)
- [F. Problemas frecuentes](#f-problemas-frecuentes)

> **Antes de compartir:** la rama con los últimos cambios es `feature/mejoras_seguimiento`. Debe estar subida a GitHub (`git push -u origin feature/mejoras_seguimiento`).

---

## Requisitos

| Elemento | Detalle |
|---|---|
| Docker y Docker Compose v2 | Docker Desktop en Windows; Docker Engine en Linux |
| Git | Para obtener el código |
| Internet | Imágenes, paquetes de Python, mapas (OpenStreetMap), Leaflet y trazados (OSRM) |
| Memoria libre | Se recomiendan 4 GB o más |
| Teléfono | Con la app Traccar Client |

---

## A. Instalación local (Windows)

Ejecutar en PowerShell, desde la carpeta donde se quiera el proyecto.

### A1. Obtener el código
```powershell
git clone https://github.com/materubag/ProyectoFlotaTraccar.git
```
```powershell
cd ProyectoFlotaTraccar
```
```powershell
git checkout NOMBRE_DE_LA_RAMA_A_DESPLEGAR
```

### A2. Crear `.env`
```powershell
Copy-Item .env.example .env
```
Editar `.env`:

| Variable | Qué poner |
|---|---|
| `POSTGRES_PASSWORD`, `ODOO_DB_PASSWORD`, `TRACCAR_DB_PASSWORD` | Contraseñas propias, solo letras y números |
| `GRAFANA_ADMIN_PASSWORD` | Obligatoria; sin ella Compose no arranca |
| `TRACCAR_WEBHOOK_SECRET` | 32 o más letras y números |
| `TRACCAR_ADMIN_EMAIL`, `TRACCAR_ADMIN_PASSWORD` | Cuenta inicial de Traccar, para una instalación nueva |
| Puertos | Cambiar solo si están ocupados |

Generar una clave:
```powershell
-join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object { [char]$_ })
```

Definir las contraseñas **antes del primer arranque**: las de las bases se fijan al crear el volumen.

### A3. Construir e inicializar Odoo sin datos de demostración
```powershell
docker compose build odoo
```
```powershell
docker compose up -d --wait db
```
```powershell
docker compose run --rm --entrypoint /entrypoint.sh odoo odoo -d odoo_flota -i base,fleet,portal,fleet_traccar,fleet_rutas,fleet_reports --without-demo=all --stop-after-init --no-http
```
Si cambió `ODOO_DB_NAME`, usar ese nombre. Si se omite este paso, el primer arranque instala los módulos **con** datos de demostración.

### A4. Levantar los servicios
```powershell
docker compose up -d --wait --wait-timeout 180
```
```powershell
docker compose ps
```

| Servicio | Dirección (puertos de la plantilla) |
|---|---|
| Odoo | `http://localhost:8070` |
| Traccar web | `http://localhost:8082` |
| Receptor GPS | puerto `5055` |
| Grafana | `http://localhost:3000` |
| App del pasajero | `http://localhost:8070/flota/app` |

Continuar en la [sección C](#c-configuración-inicial-ambos-casos).

---

## B. Instalación en un servidor (Linux)

### B1. Código y entorno
```bash
git clone https://github.com/materubag/ProyectoFlotaTraccar.git
cd ProyectoFlotaTraccar
git checkout NOMBRE_DE_LA_RAMA_A_DESPLEGAR
cp .env.example .env
nano .env          # completar como en A2
openssl rand -hex 24   # genera una clave
```

### B2. Asegurar antes de publicar

Ya viene aplicado en el proyecto:

| Ajuste | Dónde |
|---|---|
| Gestor de bases desactivado (`list_db = False`) | `config/odoo.conf` |
| PostgreSQL publicado solo en `127.0.0.1` | `docker-compose.yml` |
| Webs de Traccar y Grafana solo en `127.0.0.1` (`BIND_PANELES`) | `.env` |
| Sin registro público ni recuperación por correo; contraseñas de 8 o más; sesiones inactivas eliminadas a los 3 días | al instalar o actualizar `fleet_rutas` (una sola vez) |

Falta hacer en cada servidor:

1. Definir una clave maestra propia en `config/odoo.conf`, bajo `[options]`, **sin subirla a git**: `admin_passwd = UNA_CLAVE_LARGA_PROPIA`. La variable `ODOO_ADMIN_PASSWORD` de `.env` no se usa en ese archivo.
2. En el cortafuegos, abrir solo HTTPS y el puerto del receptor GPS que se vaya a usar.
3. Definir la cuenta de Traccar en `.env`, con una contraseña propia, y cambiar la contraseña inicial de Odoo en el primer acceso (sección C).
4. Publicar Odoo siempre por HTTPS (B4) y marcar la cookie de sesión como `Secure` en el proxy.

Si las pestañas de Traccar o Grafana deben abrirse desde otros equipos, poner `BIND_PANELES=0.0.0.0` (o publicarlas por el proxy HTTPS) y recrear los servicios.

### B3. Instalar y levantar
```bash
docker compose build odoo
docker compose up -d --wait db
docker compose run --rm --entrypoint /entrypoint.sh odoo odoo -d odoo_flota \
  -i base,fleet,portal,fleet_traccar,fleet_rutas,fleet_reports --without-demo=all --stop-after-init --no-http
docker compose up -d --wait --wait-timeout 180
docker compose ps
```

### B4. Acceso desde fuera

**Con dominio propio (permanente):** publicar con un proxy inverso HTTPS (Caddy, Nginx) o un túnel con nombre de Cloudflare. Odoo ya tiene `proxy_mode = True`.

**Túneles temporales (para pruebas):** la dirección cambia cada vez que se recrean.

Receptor GPS, para Traccar Client con datos móviles:
```bash
docker compose -f docker-compose.yml -f docker-compose.tunnel.yml --profile connectivity up -d tunnel-gps
docker compose -f docker-compose.yml -f docker-compose.tunnel.yml logs tunnel-gps
```
Odoo, para la app del pasajero (hacer antes B2):
```bash
docker run -d --name tunnel-odoo --network flota-net cloudflare/cloudflared:latest \
  tunnel --no-autoupdate --url http://odoo:8069
docker logs tunnel-odoo
```
Para detenerlo: `docker rm -f tunnel-odoo`.

**Pestañas Traccar y Grafana:** si Odoo se abre por HTTPS, ambos necesitan también una dirección HTTPS. Configurar la de Traccar en Ajustes de Flota → *URL de Traccar para el navegador*, y la de Grafana en los ajustes de Reportes Grafana. Con túneles en dominios distintos, el inicio de sesión dentro de la pestaña puede bloquearse; usar "Abrir en otra pestaña".

---

## C. Configuración inicial (ambos casos)

### C1. Odoo
1. Entrar en Odoo. En una instalación nueva el usuario y la contraseña iniciales son los predeterminados de Odoo (`admin`); **cambiar la contraseña de inmediato**.
2. El idioma **Español (Ecuador)** se activa solo al instalar o actualizar `fleet_rutas` (una única vez); cada usuario puede cambiarlo en sus preferencias.
3. En las preferencias de cada usuario, zona horaria **America/Guayaquil**. Sin ella las horas salen desfasadas.
4. Comprobar que el administrador tenga el rol **Administrador de Flota**.

### C2. Traccar
1. Entrar en la web de Traccar con `TRACCAR_ADMIN_EMAIL` y `TRACCAR_ADMIN_PASSWORD` de `.env`. Si se dejaron vacíos, registrar la primera cuenta desde la web.
2. En instalaciones creadas con versiones anteriores, **cambiar la contraseña** de la cuenta inicial: la antigua quedó escrita en el historial del repositorio.

### C3. Conectar Odoo con Traccar
En Flota → Configuración → Ajustes:

| Campo | Valor |
|---|---|
| URL del servidor Traccar | `http://traccar:8082` (red interna; no usar `localhost`) |
| Usuario y contraseña | Los de Traccar |
| Secreto del webhook | Dejar vacío para usar el de `.env` |
| URL para el navegador | Vacía en local; la dirección HTTPS en servidor |

En la misma pantalla están las notificaciones de la app móvil, los reportes de Grafana, los colores y el catálogo
de modelos y fabricantes. Grafana se abre desde **Indicadores → Reportes en Grafana**.

### C4. Teléfono
1. En Traccar, crear un dispositivo con el **identificador** que muestra Traccar Client.
2. En Traccar Client, servidor:
   - Misma red Wi-Fi: `http://IP_DEL_EQUIPO:5055`
   - Datos móviles: la dirección HTTPS del túnel, sin puerto
3. Precisión alta, intervalo 10 s, distancia mínima 0, ubicación permitida siempre y sin ahorro de batería.
4. En Odoo, Configuración → Conexión GPS → **Sincronizar ahora**. El vehículo aparece solo.

### C5. Rutas, pasajeros y recorridos
1. **Ruta:** Rutas y paradas → Nueva. Marcar al menos dos puntos y pulsar **Continuar con trazado**; revisar la propuesta antes de guardar.
2. **Cuentas de la app:** Flota → Configuración → *Cuentas*: crear una por una o *Importar CSV*
   (`nombre,correo,rol`). Con contraseña temporal, la app pide cambiarla.
   Marcar cada ruta como **Visible en la app** (en *Rutas y paradas*); el estudiante la sigue y elige su parada. Al conductor se le asigna
   en *Programar recorridos*.
   **Teléfono del conductor:** en Ajustes indicar la *Dirección del receptor GPS* y escanear en Traccar Client
   el código QR del vehículo (pestaña *Dispositivo y última posición*).
3. **Recorrido:** asignar ruta, vehículo, fecha y hora, **sin** marcarlo como simulado.

El PDF exige como mínimo 2 vehículos, 3 rutas con 4 puntos de control cada una y 10 recorridos documentados.

---

## Datos de demostración

Llenan los tableros, el historial, el monitoreo y la app con datos **simulados**. Sirven para mostrar el funcionamiento, no como evidencia de calidad. Requieren los servicios levantados y el módulo instalado.

Servidor (Linux), desde la raíz del proyecto:

```bash
bash scripts/datos_demo.sh crear
```

Windows:

```powershell
.\scripts\datos_demo.ps1 crear
```

| Acción | Qué hace |
|---|---|
| `crear` | 4 rutas publicadas, 5 buses, 3 semanas de recorridos con incidencias, 2 buses en ruta y el horario de las próximas dos semanas. Crea `demo.conductor@trazabus.local` y `demo.estudiante@trazabus.local` y muestra su contraseña una sola vez |
| `vivo` | Reinicia los 2 recorridos en curso y mueve sus buses en tiempo real (20 min). Ejecutarlo justo antes de presentar |
| `estado` | Cuenta lo creado |
| `borrar` | Elimina solo lo de demostración. Se niega si hay recorridos reales sobre esas rutas o buses |

Opciones: `DEMO_CLAVE` fija la contraseña; `DEMO_DIAS` (o `-Dias`) el historial; `DEMO_MINUTOS` (o `-Minutos`) la duración de `vivo`. Todo se marca como simulado, con rutas `[DEMO]` (código `SEED-`) y placas `SIM-`. No genera registros de sincronización con Traccar. Las rutas son visibles para todos los estudiantes: **borrar antes de usar el sistema en serio**.

## D. Actualizar una instalación existente

```bash
# 1. Respaldo
docker compose exec -T db pg_dump -U postgres -Fc odoo_flota > backups/antes_actualizar.dump

# 2. Código y variables nuevas (comparar .env con .env.example)
git fetch
git checkout NOMBRE_DE_LA_RAMA_A_DESPLEGAR
git pull

# 3. Imagen y módulos
docker compose build odoo
docker compose stop odoo
docker compose run --rm --entrypoint /entrypoint.sh odoo odoo -d odoo_flota \
  -i portal -u fleet_traccar,fleet_rutas,fleet_reports --stop-after-init --no-http

# 4. Recrear servicios
docker compose up -d --wait --wait-timeout 180
```
En PowerShell, hacer el respaldo con `docker exec flota-db pg_dump -U postgres -Fc odoo_flota -f /tmp/respaldo.dump` y `docker cp flota-db:/tmp/respaldo.dump backups/`.

Si la instalación ya tenía la cuenta de Traccar, no hace falta definir `TRACCAR_ADMIN_*`. Variables que deben existir: `TRACCAR_WEBHOOK_SECRET`, `GRAFANA_ADMIN_PASSWORD`, `GRAFANA_PORT`, `TRACCAR_WEB_PORT`.

Para cambios posteriores de código en Windows: `.\scripts\manage.ps1 -Action update`.

---

## E. Pruebas

### E1. Comprobación rápida

| Comprobación | Resultado esperado |
|---|---|
| `docker compose ps` | Cuatro servicios activos |
| `docker compose logs --tail=100 odoo` | Sin líneas `ERROR` ni `CRITICAL` |
| Enviar una posición desde el teléfono | Aparece en Monitoreo GPS (tabla completa: botón *Posiciones GPS*) |
| Indicadores | Resumen y tableros de análisis; **Exportar PDF** descarga la sección |
| `/flota/app` con un estudiante | Muestra las rutas visibles y las que sigue |

### E2. Recorrido real
Crear una ruta con paradas separadas al menos 150 m y un recorrido para dentro de 5 minutos.

| Acción | Qué debe ocurrir |
|---|---|
| Estar en la primera parada a la hora | El recorrido inicia solo en un minuto |
| Avanzar | Ruta y rastro en el mapa; estimación en la app |
| Salir más de 100 m durante un minuto | Incidencia de desvío |
| Superar la hora de una parada más la tolerancia | Incidencia de retraso |
| Pasar a una parada posterior sin visitar otra | Parada omitida |
| Más de 2 minutos sin enviar | Pérdida de señal |
| Llegar al destino pasando por al menos la mitad de las intermedias | El recorrido se cierra y calcula métricas |
| Indicadores → Datos: Reales | Aparecen los resultados |

Guardar capturas de cada paso, incluida una del teléfono con datos móviles.

### E3. Pruebas automáticas (equipo de desarrollo)
Requieren Python con `requirements-test.txt`, Node y PowerShell 7; las de integración crean y borran copias temporales de la base.
```powershell
python -m pip install -r requirements-test.txt
```
```powershell
python -m pytest addons/fleet_rutas/tests -q --import-mode=importlib -p no:cacheprovider
```
```powershell
node scripts/pruebas/prueba_dashboard.mjs
```
```powershell
foreach ($p in 'posiciones','dispositivos','editar_ruta','trazado','reglas','automatico','eta') { pwsh scripts/pruebas/prueba_$p.ps1 }
```
Las de integración reescriben evidencias en `docs/mejora_continua/`. Con los cambios propios ya confirmados, restaurarlas con `git checkout -- "docs/mejora_continua/ciclo_*/*.json"`.

---

## F. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| Compose pide `GRAFANA_ADMIN_PASSWORD` | Definirla en `.env` |
| Odoo no carga `fleet_rutas` | Falta actualizar módulos (sección D) |
| `module 'lib' has no attribute 'GEN_EMAIL'` | Imagen antigua: `docker compose build odoo` |
| Error de contraseña de base de datos tras editar `.env` | El volumen conserva las claves anteriores; restaurar las originales |
| Odoo no recibe posiciones | Secreto distinto o ausente; recrear con `docker compose up -d` |
| El navegador no abre el puerto 5055 | Es normal: es el receptor GPS, no una web |
| El teléfono no conecta en Wi-Fi | IP incorrecta o puerto bloqueado por el cortafuegos |
| La interfaz se ve igual tras actualizar | Recargar con Ctrl+F5; en la app del pasajero, cerrar y reabrir |
| OSRM no devuelve un trazado | Servicio público no disponible; reintentar o usar un recorrido GPS |
| Los datos no aparecen en el Panel | Revisar el filtro **Datos** (reales o simulados) |

**Nunca ejecutar `docker compose down -v`** en una instalación con información: borra los volúmenes.
