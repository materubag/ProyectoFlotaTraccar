#!/usr/bin/env bash
# Pruebas del script de despliegue con repositorios temporales y Docker simulado:
# no toca contenedores ni servidores.  Uso desde la raíz:  bash scripts/pruebas/prueba_despliegue.sh
set -uo pipefail
SCRIPT="$(cd "$(dirname "$0")/../despliegue" && pwd)/desplegar.sh"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin"

# Docker simulado: anota cada llamada y falla en lo que indique FALLAR.
cat > "$T/bin/docker" <<'EOF'
#!/usr/bin/env bash
echo "docker $*" >> "$LLAMADAS"
if [ -n "${FALLAR:-}" ] && [[ "$*" == *"$FALLAR"* ]]; then exit 1; fi
case "$*" in
  *"printenv POSTGRES_USER"*) echo postgres ;;
  *pg_dump*|*"--entrypoint tar"*) echo respaldo ;;
  *pg_restore*) cat > /dev/null ;;
esac
EOF
printf '#!/usr/bin/env bash\necho 200\n' > "$T/bin/curl"
chmod +x "$T/bin/docker" "$T/bin/curl"
export PATH="$T/bin:$PATH" LLAMADAS="$T/llamadas" FLOTA_PRUEBA=1 FLOTA_ESPERA=2
export FLOTA_DIR="$T/servidor" FLOTA_RESPALDOS="$T/respaldos" FLOTA_CERROJO="$T/cerrojo"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.autocrlf GIT_CONFIG_VALUE_0=false
export GIT_AUTHOR_NAME=p GIT_AUTHOR_EMAIL=p@example.test GIT_COMMITTER_NAME=p GIT_COMMITTER_EMAIL=p@example.test

git init -q --bare -b develop "$T/origen"
git clone -q "$T/origen" "$T/autor" 2>/dev/null
cd "$T/autor" || exit 1
git checkout -q -B develop
mkdir -p addons config docs
echo v1 > addons/modulo; echo 'services: {}' > docker-compose.yml; echo imagen > config/Dockerfile.odoo
printf '.env\n' > .gitignore
git add -A; git commit -qm v1; git push -q origin develop
git clone -q -b develop "$T/origen" "$FLOTA_DIR"
echo 'ODOO_DB_NAME=odoo_flota' > "$FLOTA_DIR/.env"

subir() { mkdir -p "$(dirname "$1")"; echo "$2" > "$1"; git add -A; git commit -qm "$2"; git push -q origin develop; }
version() { git -C "$FLOTA_DIR" rev-parse HEAD; }
llamo() { grep -qF -- "$1" "$LLAMADAS"; }
fallos=0 total=0
comprobar() { total=$((total + 1)); if eval "$2"; then echo "ok    $1"; else echo "FALLA $1"; fallos=$((fallos + 1)); fi; }
desplegar() { : > "$LLAMADAS"; bash "$SCRIPT" "$@" > "$T/salida" 2>&1; codigo=$?; }

desplegar
comprobar 'sin cambios no llama a Docker' '[ $codigo = 0 ] && [ ! -s "$LLAMADAS" ]'

subir docs/nota texto
desplegar
comprobar 'solo documentación: actualiza sin reiniciar' '[ $codigo = 0 ] && [ "$(version)" = "$(git rev-parse HEAD)" ] && [ ! -s "$LLAMADAS" ]'

subir addons/modulo v2
desplegar
[ $codigo = 0 ] || cat "$T/salida"
comprobar 'cambio de módulo: despliega' '[ $codigo = 0 ] && [ "$(cat "$FLOTA_RESPALDOS/desplegado")" = "$(git rev-parse HEAD)" ]'
comprobar 'respalda antes de actualizar' '[ "$(grep -n pg_dump "$LLAMADAS" | head -1 | cut -d: -f1)" -lt "$(grep -n -- "-u fleet_traccar" "$LLAMADAS" | cut -d: -f1)" ]'
comprobar 'sin cambiar la imagen no la construye' '! llamo "compose build"'
comprobar 'no restaura la base' '! llamo "RENAME TO"'

bueno=$(version)
subir addons/modulo v3
FALLAR='-u fleet_traccar' desplegar
comprobar 'si falla la actualización, avisa con error' '[ $codigo != 0 ]'
comprobar 'vuelve al código anterior' '[ "$(version)" = "$bueno" ]'
comprobar 'restaura la base y conserva la fallida' 'llamo "RENAME TO odoo_flota_fallida_" && llamo "ALTER DATABASE odoo_flota_restaurando RENAME TO odoo_flota"'
comprobar 'vuelve a levantar Odoo' 'llamo "compose up -d db odoo"'

desplegar
comprobar 'no reintenta solo un commit fallido' '[ $codigo = 0 ] && [ ! -s "$LLAMADAS" ] && [ "$(version)" = "$bueno" ]'

subir config/Dockerfile.odoo imagen2
desplegar
comprobar 'un commit nuevo se despliega y construye la imagen' '[ $codigo = 0 ] && llamo "compose build odoo" && [ ! -f "$FLOTA_RESPALDOS/fallido" ]'

subir addons/modulo v4
antes=$(version)
FALLAR='pg_dump' desplegar
comprobar 'sin respaldo no se actualiza ni se restaura' '[ $codigo != 0 ] && ! llamo "-u fleet_traccar" && ! llamo "RENAME TO" && [ "$(version)" = "$antes" ]'

desplegar --forzar
comprobar '--forzar reintenta' '[ $codigo = 0 ] && llamo "-u fleet_traccar" && [ "$(version)" = "$(git rev-parse HEAD)" ]'

subir addons/modulo v5
git -C "$FLOTA_DIR" pull -q
desplegar
comprobar 'despliega aunque antes se hiciera git pull a mano' '[ $codigo = 0 ] && llamo "-u fleet_traccar"'

echo local >> "$FLOTA_DIR/addons/modulo"
subir addons/modulo v6
desplegar
comprobar 'con cambios locales no toca nada' '[ $codigo != 0 ] && [ ! -s "$LLAMADAS" ]'

echo "$((total - fallos)) de $total correctas"
[ "$fallos" = 0 ] || { echo '--- última salida ---'; cat "$T/salida"; exit 1; }
