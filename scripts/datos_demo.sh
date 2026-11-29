#!/usr/bin/env bash
# Datos de demostración (simulados). Uso desde la raíz del proyecto:
#   bash scripts/datos_demo.sh crear | vivo | borrar | estado
# Opcionales: DEMO_DIAS=21  DEMO_MINUTOS=20  DEMO_CLAVE=...  DEMO_DB=odoo_flota
set -euo pipefail
cd "$(dirname "$0")/.."
accion="${1:-estado}"
db="${DEMO_DB:-}"
if [ -z "$db" ] && [ -f .env ]; then
  db="$(grep -m1 '^ODOO_DB_NAME=' .env | cut -d= -f2- | tr -d '\r ' || true)"
fi
db="${db:-odoo_flota}"
echo ">>> Datos de demostración: $accion en la base $db"
salida="$(mktemp)"
trap 'rm -f "$salida"' EXIT
docker compose exec -T \
  -e "DEMO_ACCION=$accion" -e "DEMO_DIAS=${DEMO_DIAS:-}" -e "DEMO_MINUTOS=${DEMO_MINUTOS:-}" \
  -e "DEMO_CLAVE=${DEMO_CLAVE:-}" -e PYTHONUNBUFFERED=1 \
  odoo /entrypoint.sh odoo shell -d "$db" --no-http --max-cron-threads=0 --log-level=error \
  < scripts/datos_demo.py | tee "$salida" | grep -v '^DEMO_OK' || true
grep -q '^DEMO_OK' "$salida" || { echo "La acción no se completó." >&2; exit 1; }
