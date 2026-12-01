#!/usr/bin/env bash
# Despliega la rama develop en el servidor: respalda, actualiza y comprueba.
#
#   sudo bash scripts/despliegue/desplegar.sh                      despliega lo nuevo
#   sudo bash scripts/despliegue/desplegar.sh --forzar             repite el despliegue actual
#   sudo bash scripts/despliegue/desplegar.sh --activar-automatico [minutos]
#   sudo bash scripts/despliegue/desplegar.sh --desactivar-automatico
#   sudo bash scripts/despliegue/desplegar.sh --estado
#
# Si la actualización falla vuelve al código anterior y restaura la base de Odoo
# desde el respaldo hecho con Odoo detenido. La base fallida se conserva.
set -Eeuo pipefail

RAMA=${FLOTA_RAMA:-develop}
RESPALDOS=${FLOTA_RESPALDOS:-/var/backups/flota}
CONSERVAR=${FLOTA_CONSERVAR:-10}
ESPERA=${FLOTA_ESPERA:-180}
CERROJO=${FLOTA_CERROJO:-/run/lock/flota-despliegue.lock}
INSTALADO=/usr/local/sbin/desplegar-flota
UNIDAD=/etc/systemd/system/flota-despliegue
MODULOS=fleet_traccar,fleet_rutas,fleet_reports

aviso() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
morir() { aviso "ERROR: $*" >&2; exit 1; }

carpeta_proyecto() {
  if [ -n "${FLOTA_DIR:-}" ]; then echo "$FLOTA_DIR"; return; fi
  local aqui
  aqui=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd || true)
  if [ -f "$aqui/docker-compose.yml" ]; then echo "$aqui"; else echo /opt/docker/ProyectoFlotaTraccar; fi
}

# Git se ejecuta como dueño de la carpeta para no cambiar los permisos de los archivos.
g() {
  local dueno
  dueno=$(stat -c %U "$DIR")
  if [ "$(id -u)" = 0 ] && [ "$dueno" != root ]; then
    runuser -u "$dueno" -- env HOME="$(getent passwd "$dueno" | cut -d: -f6)" git -C "$DIR" "$@"
  else
    git -C "$DIR" "$@"
  fi
}

ajuste() { # ajuste NOMBRE VALOR_POR_DEFECTO   (lee .env sin ejecutarlo)
  local valor
  valor=$(sed -n "s/^$1=//p" .env 2>/dev/null | tail -n1 | tr -d '\r"' || true)
  echo "${valor:-$2}"
}

cambio() { ! g diff --quiet "$ANTERIOR" "$NUEVO" -- "$@"; }

sql() { docker exec flota-db psql -U "$PGU" -d postgres -v ON_ERROR_STOP=1 -Atc "$1"; }

responde() {
  local limite=$((SECONDS + ESPERA))
  until [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PUERTO/web/login")" = 200 ]; do
    [ "$SECONDS" -lt "$limite" ] || return 1
    sleep 3
  done
}

respaldar() {
  aviso "Respaldando en $COPIA"
  docker exec flota-db pg_dump -U "$PGU" -Fc "$BASE" > "$COPIA/odoo.dump"
  docker exec -i flota-db pg_restore -l < "$COPIA/odoo.dump" > /dev/null
  docker exec flota-db pg_dump -U "$PGU" -Fc "$(ajuste TRACCAR_DB_NAME traccar)" > "$COPIA/traccar.dump"
  docker compose run --rm -T --no-deps --entrypoint tar odoo -C /var/lib/odoo -czf - . \
    < /dev/null > "$COPIA/odoo_datos.tgz"
  cp .env "$COPIA/env"
  if [ -f config/odoo.conf ]; then cp config/odoo.conf "$COPIA/"; fi
}

restaurar_base() {
  local temporal="${BASE}_restaurando" fallida="${BASE}_fallida_$MARCA"
  aviso "Restaurando la base de Odoo desde el respaldo"
  sql "DROP DATABASE IF EXISTS $temporal" &&
  sql "CREATE DATABASE $temporal OWNER $(ajuste ODOO_DB_USER odoo)" &&
  docker exec -i flota-db pg_restore -U "$PGU" -d "$temporal" --exit-on-error < "$COPIA/odoo.dump" &&
  sql "ALTER DATABASE $BASE ALLOW_CONNECTIONS false" &&
  sql "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$BASE'" > /dev/null &&
  sql "ALTER DATABASE $BASE RENAME TO $fallida" &&
  sql "ALTER DATABASE $temporal RENAME TO $BASE" &&
  aviso "Base restaurada. La fallida quedó como $fallida"
}

revertir() {
  local codigo=$?
  trap - ERR
  set +e
  aviso "ERROR: falló el despliegue de ${NUEVO:0:7}. Volviendo a ${ANTERIOR:0:7}."
  echo "$NUEVO" > "$RESPALDOS/fallido"
  g reset -q --keep "$ANTERIOR" || aviso "No se pudo volver al código anterior: revíselo a mano."
  if [ "$BASE_TOCADA" = 1 ]; then
    docker compose stop odoo
    restaurar_base || { aviso "NO se pudo restaurar la base. Respaldo: $COPIA/odoo.dump. Odoo queda detenido."; exit 1; }
  fi
  if [ "$ODOO_DETENIDO" = 1 ] || [ "$BASE_TOCADA" = 1 ]; then
    if cambio config/Dockerfile.odoo; then docker compose build odoo; fi
    docker compose up -d db odoo traccar grafana
    if cambio traccar; then docker compose restart traccar; fi
    if cambio config/grafana; then docker compose restart grafana; fi
    responde && aviso "Odoo volvió a responder con la versión anterior." || aviso "Odoo no responde: revise 'docker logs flota-odoo'."
  fi
  aviso "Registro: $COPIA/despliegue.log"
  exit "$((codigo == 0 ? 1 : codigo))"
}

desplegar() {
  local forzar=$1
  cd "$DIR" || morir "No existe $DIR"
  [ -f docker-compose.yml ] && [ -f .env ] || morir "Faltan docker-compose.yml o .env en $DIR"
  [ "$(g rev-parse --abbrev-ref HEAD)" = "$RAMA" ] || morir "El servidor no está en la rama $RAMA"
  [ -z "$(g status --porcelain --untracked-files=no)" ] || morir "Hay cambios locales sin guardar en $DIR; no se toca nada."

  g fetch -q origin "$RAMA"
  NUEVO=$(g rev-parse FETCH_HEAD)
  # Lo desplegado puede ser anterior al código descargado (por ejemplo, tras un git pull manual).
  ANTERIOR=$(cat "$RESPALDOS/desplegado" 2>/dev/null || g rev-parse HEAD)
  g merge-base --is-ancestor HEAD "$NUEVO" || morir "El servidor tiene commits que no están en origin/$RAMA."

  if [ "$forzar" != 1 ]; then
    [ "$NUEVO" != "$ANTERIOR" ] || { [ -t 1 ] && aviso "Sin cambios: ya está en ${NUEVO:0:7}."; return 0; }
    # Un commit que ya falló no se reintenta solo.
    if [ "$NUEVO" = "$(cat "$RESPALDOS/fallido" 2>/dev/null)" ]; then
      [ -t 1 ] && aviso "${NUEVO:0:7} ya falló; corrija y suba otro commit, o use --forzar."
      return 0
    fi
  fi

  local servicios=0 modulos=0
  if [ "$forzar" = 1 ] || cambio addons config docker-compose.yml traccar scripts/estado_base.py; then servicios=1; fi
  if [ "$forzar" = 1 ] || cambio addons; then modulos=1; fi

  if [ "$servicios" = 0 ]; then
    g merge -q --ff-only "$NUEVO"
    echo "$NUEVO" > "$RESPALDOS/desplegado"
    aviso "${NUEVO:0:7} no cambia la aplicación: código actualizado sin reiniciar."
    return 0
  fi

  PGU=$(docker exec flota-db printenv POSTGRES_USER)
  BASE=$(ajuste ODOO_DB_NAME odoo_flota)
  PUERTO=$(ajuste ODOO_PORT 8070)
  MARCA=$(date +%Y%m%d_%H%M%S)
  COPIA="$RESPALDOS/$MARCA"
  mkdir -p "$COPIA"
  exec > >(tee -a "$COPIA/despliegue.log") 2>&1
  aviso "Desplegando ${ANTERIOR:0:7} -> ${NUEVO:0:7}"
  g --no-pager log --oneline "$ANTERIOR..$NUEVO"

  ODOO_DETENIDO=0 BASE_TOCADA=0
  trap revertir ERR
  g merge -q --ff-only "$NUEVO"
  docker compose config -q
  if [ "$forzar" = 1 ] || cambio config/Dockerfile.odoo; then
    aviso "Construyendo la imagen de Odoo"
    docker compose build odoo
  fi

  ODOO_DETENIDO=1
  docker compose stop odoo
  respaldar
  if [ "$modulos" = 1 ]; then
    aviso "Actualizando módulos: $MODULOS"
    BASE_TOCADA=1
    docker compose run --rm -T --entrypoint /entrypoint.sh odoo \
      odoo -d "$BASE" -u "$MODULOS" --stop-after-init --no-http < /dev/null
  fi

  aviso "Levantando los servicios"
  docker compose up -d db odoo traccar grafana
  # Estos archivos se leen al arrancar: compose no reinicia el contenedor por sí solo.
  if cambio traccar; then docker compose restart traccar; fi
  if [ "$forzar" = 1 ] || cambio config/grafana; then docker compose restart grafana; fi
  if cambio config/odoo.conf; then docker compose restart odoo; fi
  responde || { aviso "Odoo no respondió en $ESPERA s."; false; }
  trap - ERR

  echo "$NUEVO" > "$RESPALDOS/desplegado"
  rm -f "$RESPALDOS/fallido"
  docker compose ps --format '{{.Name}} {{.Status}}' || true
  aviso "Errores de Odoo desde el arranque: $(docker logs --since 2m flota-odoo 2>&1 | grep -cE ' (ERROR|CRITICAL) ' || true)"
  # Se conservan los últimos respaldos.
  find "$RESPALDOS" -mindepth 1 -maxdepth 1 -type d -name '20*' | sort -r | tail -n +"$((CONSERVAR + 1))" | xargs -r rm -rf --
  aviso "Despliegue terminado: ${NUEVO:0:7}. Respaldo en $COPIA"
}

activar() {
  local minutos=$1
  [[ "$minutos" =~ ^[1-9][0-9]*$ ]] || morir "Indique los minutos como un número entero."
  # Copia fuera del repositorio: un cambio subido a Git no altera lo que ejecuta root.
  install -m 755 "${BASH_SOURCE[0]}" "$INSTALADO"
  cat > "$UNIDAD.service" <<EOF
[Unit]
Description=Despliegue de Flota desde la rama $RAMA
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
Environment=FLOTA_DIR=$DIR
Environment=HOME=/root
ExecStart=$INSTALADO
EOF
  cat > "$UNIDAD.timer" <<EOF
[Unit]
Description=Busca cambios en $RAMA cada $minutos minutos

[Timer]
OnBootSec=3min
OnUnitInactiveSec=${minutos}min

[Install]
WantedBy=timers.target
EOF
  systemctl daemon-reload
  systemctl enable --now flota-despliegue.timer
  systemctl restart flota-despliegue.timer
  aviso "Despliegue automático activado cada $minutos min. Registro: journalctl -u flota-despliegue"
}

desactivar() {
  systemctl disable --now flota-despliegue.timer 2>/dev/null || true
  rm -f "$UNIDAD.service" "$UNIDAD.timer"
  systemctl daemon-reload
  aviso "Despliegue automático desactivado."
}

estado() {
  cd "$DIR"
  aviso "Desplegado: $(cut -c1-7 "$RESPALDOS/desplegado" 2>/dev/null || echo 'sin registro')"
  aviso "Código: $(g --no-pager log --oneline -1)"
  if [ -f "$RESPALDOS/fallido" ]; then aviso "Último fallido: $(cut -c1-7 "$RESPALDOS/fallido")"; fi
  systemctl list-timers flota-despliegue.timer --no-pager 2>/dev/null || true
}

principal() {
  DIR=$(carpeta_proyecto)
  if [ -z "${FLOTA_PRUEBA:-}" ] && [ "$(id -u)" != 0 ]; then morir "Ejecútelo con sudo."; fi
  # Git y Docker necesitan archivos legibles; los respaldos se protegen cerrando su carpeta.
  umask 022
  case "${1:-}" in
    --activar-automatico) activar "${2:-5}"; return ;;
    --desactivar-automatico) desactivar; return ;;
    --estado) estado; return ;;
    ''|--forzar) ;;
    *) morir "Opción desconocida: $1" ;;
  esac
  mkdir -p "$RESPALDOS"
  chmod 700 "$RESPALDOS"
  if command -v flock > /dev/null; then
    exec 9> "$CERROJO"
    flock -n 9 || { aviso "Ya hay un despliegue en marcha."; return 0; }
  fi
  desplegar "$([ "${1:-}" = --forzar ] && echo 1 || echo 0)"
}

# Todo dentro de funciones y con salida explícita: el script puede actualizarse a sí mismo.
principal "$@"; exit
