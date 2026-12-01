# Despliegue desde `develop`

El script `scripts/despliegue/desplegar.sh` actualiza el servidor con lo que haya en `origin/develop`.

## Primera vez

En la terminal del servidor:

```bash
cd /opt/docker/ProyectoFlotaTraccar
sudo -u serverhouse git pull --ff-only origin develop
sudo bash scripts/despliegue/desplegar.sh --forzar
```

Para que se despliegue solo, revisando cambios cada 5 minutos:

```bash
sudo bash scripts/despliegue/desplegar.sh --activar-automatico 5
```

Desde ahí basta con subir (`git push`) o fusionar cambios en `develop`.

## Uso diario

| Acción | Comando |
|---|---|
| Desplegar ahora | `sudo desplegar-flota` |
| Repetir el despliegue actual | `sudo desplegar-flota --forzar` |
| Ver qué está desplegado | `sudo desplegar-flota --estado` |
| Ver el registro automático | `journalctl -u flota-despliegue -n 100` |
| Desactivar el automático | `sudo desplegar-flota --desactivar-automatico` |

`desplegar-flota` existe después de activar el modo automático. Sin activarlo, use
`sudo bash scripts/despliegue/desplegar.sh` desde la carpeta del proyecto.

## Qué hace

1. Descarga `develop`. Si no hay commits nuevos, termina.
2. Si el cambio no toca la aplicación (documentación, pruebas), actualiza el código sin reiniciar.
3. Si la toca: construye la imagen cuando cambia `config/Dockerfile.odoo`, detiene Odoo y respalda
   las bases de Odoo y Traccar, los archivos de Odoo, `.env` y `odoo.conf`.
4. Actualiza los módulos, levanta los servicios y espera a que la página de inicio responda.

Los respaldos quedan en `/var/backups/flota/<fecha>`, solo accesibles para root. Contienen claves:
no los comparta. Se conservan los 10 últimos.

## Si algo falla

El script vuelve al commit anterior y, si ya había empezado a actualizar los módulos, restaura la
base de Odoo desde el respaldo. La base fallida se conserva como `odoo_flota_fallida_<fecha>` para
revisarla; elimínela cuando ya no la necesite. El commit que falló no se reintenta solo: suba una
corrección o use `--forzar`.

No hace nada si la carpeta del servidor tiene cambios locales, otra rama o commits propios.

## Precauciones

- Cada despliegue deja Odoo fuera de servicio unos minutos. Antes de una presentación, desactive el
  modo automático.
- Con el modo automático, quien pueda subir a `develop` decide qué se ejecuta en el servidor
  (incluido `docker-compose.yml`). Limite quién puede fusionar en esa rama.
- La copia instalada en `/usr/local/sbin/desplegar-flota` no cambia con Git. Si se modifica el
  script, repita `--activar-automatico`.

## Pruebas

`bash scripts/pruebas/prueba_despliegue.sh` comprueba el flujo con repositorios temporales y Docker
simulado.
