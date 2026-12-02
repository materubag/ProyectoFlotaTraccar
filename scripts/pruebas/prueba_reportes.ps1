# Reportes de la PWA sobre una copia temporal: reglas con el ORM real, sesiones HTTP y, si hay
# Playwright instalado, la pantalla. No modifica la base del proyecto.
# Uso desde la raíz:  pwsh scripts/pruebas/prueba_reportes.ps1
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/servidor_temporal.ps1"
Stop-ServidorTemporal   # por si una ejecución anterior se interrumpió
$db = 'codex_reports_20261129'
$existe = docker exec flota-db psql -U postgres -At -c "select 1 from pg_database where datname='$db'"
if ($existe) { throw "Ya existe la base '$db'. Revísela y elimínela antes de repetir." }
try {
    docker exec flota-db sh -c "createdb -U postgres -O odoo $db && pg_dump -U postgres odoo_flota | psql -U postgres -q -v ON_ERROR_STOP=1 -d $db >/dev/null && psql -U postgres -q -d $db -c 'update ir_cron set active=false'"
    if ($LASTEXITCODE) { throw 'Falló la copia' }
    docker exec flota-odoo cp -a /var/lib/odoo/filestore/odoo_flota "/var/lib/odoo/filestore/$db"
    docker exec flota-odoo /entrypoint.sh odoo -d $db -u fleet_traccar,fleet_rutas --stop-after-init --no-http --max-cron-threads=0 --log-level=error
    if ($LASTEXITCODE) { throw 'Falló la actualización de módulos' }
    $salida = Get-Content -Raw -Encoding utf8 "$PSScriptRoot/prueba_reportes.py" |
        docker exec -i flota-odoo /entrypoint.sh odoo shell -d $db --no-http --max-cron-threads=0 --log-level=critical 2>&1
    $resultado = $salida | Where-Object { "$_" -like 'RESULT:*' } | Select-Object -Last 1
    if (-not $resultado) { $salida | Select-Object -Last 30; throw 'La prueba del modelo falló' }
    $resultado
    docker exec -d flota-odoo /entrypoint.sh odoo -d $db "--db-filter=^$db`$" --http-port=8079 --longpolling-port=8078 --max-cron-threads=0 --log-level=critical
    $listo = $false
    foreach ($i in 1..60) {
        docker exec flota-odoo python3 -c "import requests; requests.get('http://127.0.0.1:8079/web/login', timeout=5).raise_for_status()" 2>$null
        if (-not $LASTEXITCODE) { $listo = $true; break }
        Start-Sleep 2
    }
    if (-not $listo) { throw 'El Odoo temporal no respondió' }
    docker exec flota-odoo python3 /scripts/pruebas/prueba_reportes_http.py
    if ($LASTEXITCODE) { throw 'Falló la prueba HTTP' }
    python -c "import playwright" 2>$null
    if ($LASTEXITCODE) { 'Pantalla no probada: falta Playwright (pip install playwright).' }
    else {
        New-Item -ItemType Directory -Force tmp/pdfs | Out-Null
        docker cp flota-odoo:/tmp/codex_reports_sample.json tmp/pdfs/reports-sample.json
        python "$PSScriptRoot/prueba_reportes_navegador.py"
        if ($LASTEXITCODE) { throw 'Falló la prueba de pantalla' }
    }
}
finally {
    Stop-ServidorTemporal
    docker exec flota-db dropdb -U postgres --if-exists --force $db
    docker exec flota-odoo sh -c "rm -rf /var/lib/odoo/filestore/$db /tmp/codex_reports_*"
}
