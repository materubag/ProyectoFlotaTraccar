# Aplicación móvil Mi Ruta

Implementada en `fleet_rutas` para Odoo 16. No requiere otro servicio web.

## Acceso y roles

- **Usuario de la aplicación:** usuario de tipo Portal, con el permiso `Acceso a Flota / Usuario de la aplicación`. Entra en `/flota/app`. No puede abrir el panel `/web` ni los mapas, importadores y editores administrativos anteriores.
- **Administrador de Flota:** usuario interno con `Acceso a Flota / Administrador de Flota`. Entra en `/web`. Gestiona rutas, vehículos, recorridos e incidencias. No puede consultar la PWA como pasajero.
- Los administradores de Ajustes reciben automáticamente el rol Administrador de Flota al actualizar el módulo. Solo estos administradores pueden crear usuarios y configurar claves push.
- Las cuentas existentes no se convierten automáticamente a Portal. Para una cuenta de pasajero existente, quitar permisos internos y elegir Portal antes de asignar el rol de la aplicación. No asignar ambos roles a una cuenta.
- En **Flota / Configuración / Cuentas**, crear las cuentas (una por una o con **Importar CSV**), cambiar su rol, restablecer la contraseña o desactivarlas. La contraseña temporal se muestra una sola vez y la app pide cambiarla.
- Cada ruta marcada como **Visible en la app** aparece en *Explorar*; el usuario elige cuáles seguir. En la pestaña **Aplicación móvil** de la ruta se pueden revisar o corregir los seguidores.

Los pasajeros no tienen ACL sobre los modelos operativos. Las API devuelven campos explícitos, filtrando las rutas por el usuario de la sesión antes de elevar permisos. El historial y sus posiciones vuelven a comprobar la asignación. Las solicitudes POST utilizan la protección CSRF de Odoo.

## Pantallas del conductor

Permiso `Acceso a Flota / Conductor`. El recorrido se le asigna en **Programar recorridos**.

- **Mi turno:** agenda del día: el recorrido en curso, los que faltan por salir (con estado del GPS e inicio) y, plegados al final, los terminados.
- **Seguimiento:** siguiente parada (tiempo, distancia por la ruta y atraso), mapa con la ruta, las paradas y el bus, estado del GPS, novedades y cierre. Se abre solo al iniciar un recorrido o al entrar con uno en curso. La distancia y la hora estimada se omiten si no hay señal vigente o el bus está fuera de la ruta.
- **Horario:** recorridos asignados de la semana, por día (4 semanas atrás y 12 adelante), con **Descargar PDF** en tabla por hora y día.
- **Historial:** recorridos propios de los últimos 30 días, con horas reales, paradas, trazado GPS e incidencias.
- **Justificar:** en cada incidencia propia puede escribir de 10 a 500 caracteres y corregirlos mientras siga abierta. No se admite en novedades que él mismo reportó, ni en incidencias resueltas o marcadas como falso positivo. Justificar no resuelve ni valida: el administrador lo lee en la incidencia (y en **Historial** de Odoo) y decide.

## Horario

En **Programar recorridos → Nuevo → Horario repetido** se elige la ruta, el periodo (hasta 200 días), los días de servicio, una o varias salidas (hora, vehículo y conductor) y los feriados. **Revisar horario** muestra qué se creará y qué no. Si alguna salida cae en un horario ocupado, se indica con cuál choca (fecha, horas, ruta, bus y conductor) y no se crea nada salvo que se corrija o se elija **Crear solo los libres**. El mismo control se aplica a una salida suelta y a la ficha del recorrido. **Crear** genera recorridos normales (máximo 300), que se editan uno a uno. En uno de ellos, **Anular esta y las siguientes** cancela el resto del horario sin tocar los anteriores. Para cambiar un horario, anúlelo desde la fecha deseada y créelo de nuevo.

## Puesta en marcha

El servicio Odoo ahora usa `config/Dockerfile.odoo` para incluir `pywebpush`.

```powershell
docker compose build odoo
docker compose up -d db traccar
docker compose stop odoo
docker compose run --rm --entrypoint /entrypoint.sh odoo odoo -d odoo_flota -u fleet_rutas --stop-after-init --no-http
docker compose up -d odoo
```

Usar el nombre real de la base si difiere de `odoo_flota`. La actualización usa directamente el entrypoint oficial de Odoo. En una base nueva, usar el arranque normal del proyecto para instalar los módulos antes de actualizar. Hacer un respaldo antes de actualizar una base con datos.

Abrir `http://localhost:8070/flota/app` en desarrollo. Para acceder desde un teléfono e instalar la PWA, publicar Odoo mediante **HTTPS** y un dominio accesible desde el teléfono. En Android usar Instalar app o el menú del navegador. En iPhone usar Compartir / Agregar a pantalla de inicio.

## Traccar y frecuencia

Se reutilizan las credenciales del servidor y la integración Traccar existente. Vincular cada vehículo a su dispositivo y comenzar un recorrido con una ruta asignada. El webhook existente recibe posiciones; su secreto debe estar configurado tanto en Traccar como en Odoo. La sincronización programada existente sirve como respaldo.

La PWA consulta Odoo cada **5 segundos** mientras está visible. No inventa posiciones cuando no existe señal. Marca posiciones de más de **120 segundos** como desactualizadas y muestra su fecha real. Sin un recorrido en curso no muestra un vehículo en vivo. La latencia real depende del GPS, Traccar y el webhook; el sondeo no acelera la recepción del GPS.

El mapa de referencia conecta las paradas con una línea discontinua: no representa una ruta vial calculada. El historial muestra posiciones GPS reales del recorrido, con hasta aproximadamente 1500 puntos muestreados, incluidos el primero y el último. Los recorridos se paginan de veinte en veinte. Este historial contiene recorridos de las rutas actualmente asignadas, no prueba que el pasajero haya abordado el transporte.

Leaflet 1.9.4 se sirve desde los estáticos de la aplicación, con su licencia y hashes de integridad verificados. El mapa de fondo usa OpenStreetMap y requiere Internet. Sin ese fondo, los marcadores y trazados pueden dibujarse igualmente. La aplicación no conserva posiciones, sesiones ni documentos autenticados en la caché offline; solo guarda recursos públicos y una pantalla sin conexión.

## Avisos y notificaciones push

Los avisos dentro de la aplicación funcionan al recibir nuevas incidencias, sin configurar push. Se muestran las últimas cien incidencias pendientes de las rutas asignadas, excluyendo falsos positivos.

Para recibir notificaciones con la aplicación cerrada:

1. Reconstruir Odoo con la dependencia `pywebpush` y habilitar HTTPS.
2. En Flota / Configuración / Ajustes, sección **Aplicación móvil**, indicar un contacto válido como `mailto:soporte@universidad.edu.ec` y guardar.
3. Pulsar **Generar claves de notificaciones**. La clave privada queda en parámetros restringidos al administrador y nunca se entrega al navegador. No se reemplazan claves existentes para conservar las suscripciones.
4. En la PWA, abrir Avisos / Activar notificaciones y aceptar el permiso del navegador. En iPhone se necesita una PWA instalada compatible con Web Push.

Las incidencias nuevas se encolan al crearse y el cron entrega lotes de diez cada minuto. El envío en segundo plano puede tardar aproximadamente un minuto o más por carga, reintentos, sistema operativo y servicio push; no se garantiza entrega instantánea. Los avisos dentro de la aplicación se detectan en el siguiente sondeo de cinco segundos desde que Odoo registra la incidencia.

La cola comprueba nuevamente la asignación, el rol y el estado del usuario antes de enviar, descarta incidencias resueltas o falsas y avisos con más de 24 horas, reintenta fallos hasta cinco veces y desactiva suscripciones vencidas HTTP 404/410. Solo permite endpoints HTTPS de los proveedores push admitidos, para impedir solicitudes a la red interna. La entrega tiene semántica de al menos una vez; una etiqueta por incidencia reduce duplicados en el dispositivo. Los mensajes no incluyen coordenadas GPS. Desactivar notificaciones elimina la suscripción de ese dispositivo; Salir también la retira antes de cerrar la sesión.

## Reportes personales

En la barra inferior, **Reportes** abre **Reportes del usuario en tiempo real**. Incluye ubicación opcional del teléfono, buses en curso, historial reciente, gráficos de puntualidad, cumplimiento de paradas, incidencias por tipo y actividad semanal. Los KPIs resumen los últimos 30 días: completados, en curso, kilómetros, duración media, puntualidad, paradas cumplidas e incidencias. Se excluyen datos simulados. Sin muestras se muestra «Sin muestra». La puntualidad cuenta las paradas dentro de la tolerancia sobre todas las paradas registradas de recorridos terminados, incluidas las omisiones.

La puntualidad se presenta en un anillo con tres categorías: dentro de tolerancia, fuera de tolerancia y sin visita registrada. El cumplimiento usa una barra de progreso de 0 a 100%, con el número de paradas visitadas y el total. La duración se muestra en una línea temporal de hasta 60 viajes completados, ordenados por su inicio real, y permite desplegar los valores individuales. Un único viaje se representa con un punto; sin horas válidas no se inventa una duración.

En **Ver en el mapa**, o seleccionando una tarjeta del historial, se puede alternar entre las ubicaciones actuales y el trazado GPS de un viaje. El inicio se marca en verde y el último punto en azul. Solo se consultan viajes reales del mismo alcance y período del reporte, con permiso validado nuevamente en cada petición; no se expone GPS de otros viajes. El PDF incluye el trazado seleccionado, o el viaje más reciente si no se seleccionó ninguno, y conserva el anillo, el progreso y la línea temporal. Su vista geográfica utiliza los puntos GPS sin mapa de fondo.

Los pasajeros consultan recorridos de las rutas publicadas que siguen; no se acredita un abordaje. Los conductores consultan únicamente sus asignaciones. Si una cuenta tiene ambos roles, Reportes utiliza el alcance de conductor. El período incluye hasta 1000 recorridos y lo advierte si se alcanza ese límite. El listado presenta los 20 más recientes y ofrece acceso al historial existente.

**Descargar PDF** genera un documento privado con KPIs, gráficos, posiciones de los buses y el historial reciente, con fecha y período de la captura. La ubicación del teléfono se mantiene en memoria local, se retira al salir del apartado o al ocultar la app y no se incluye en el PDF. Requiere permiso y un contexto seguro (HTTPS o localhost). Los mapas requieren Internet; sin mapa las coordenadas y cifras siguen disponibles.

Grafana se consulta desde Odoo mediante [su API de consultas de datasource](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/api-legacy/data_source/), con SQL fijo sobre `odoo-pg` y solo IDs autorizados calculados por el servidor. La PWA recibe cifras, nunca credenciales, SQL ni acceso al dashboard global. Los gráficos de la PWA y el PDF se calculan con el mismo conjunto autorizado en Odoo; el bloque Grafana contrasta completados, distancia y duración media cada 30 segundos. La consulta principal se actualiza cada 5 segundos mientras el apartado está visible. Si Grafana falla, las estadísticas de Odoo continúan y se indica el fallo.

Después de actualizar el código, recrear únicamente Odoo con `docker compose up -d --no-deps odoo` para aplicar las variables de conexión internas y reiniciar sus procesos. No se añaden tablas ni campos persistentes. `GRAFANA_REPORTS_TOKEN` permite usar una cuenta de servicio; si está vacío, el servidor usa las credenciales Grafana configuradas en `.env`. Las credenciales solo se transmiten por la red interna de Docker. Recargar la PWA para recibir los estáticos nuevos.

## Validación

```powershell
.venv/Scripts/python.exe scripts/verificar_fuentes.py
.venv/Scripts/python.exe -m pytest addons/fleet_rutas/tests -q -p no:cacheprovider
node --check addons/fleet_rutas/static/mobile/app.js
node --check addons/fleet_rutas/static/mobile/sw.js
```

Las pruebas aisladas comprueban las fronteras de rol, el filtrado de rutas, el rechazo de un historial ajeno y los destinos push permitidos. No sustituyen las pruebas de instalación y de permisos ORM en un Odoo real.

Verificar en una instancia de prueba: inicio de sesión de ambos roles; rechazo cruzado de `/web` y `/flota/app`; usuario sin rutas; dos pasajeros con rutas diferentes; acceso directo a historial ajeno; recepción de GPS vía webhook; incidencia y revocación de asignación; instalación y push en un teléfono real; logout y ausencia de datos privados offline.

Referencias: [seguridad de Odoo 16](https://www.odoo.com/documentation/16.0/developer/reference/backend/security.html), [PushManager](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe), [pywebpush](https://github.com/web-push-libs/pywebpush).
