# Carga HTTP (1, 10 y 25 usuarios) sobre una copia temporal. No modifica la base del proyecto.
# Uso desde la raíz:  pwsh scripts/pruebas/prueba_carga.ps1 -Salida resultado.json
param([string]$Salida = '')
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/servidor_temporal.ps1"
Stop-ServidorTemporal   # por si una ejecución anterior se interrumpió
$db = 'prueba_carga'
$existe = docker exec flota-db psql -U postgres -At -c "select 1 from pg_database where datname='$db'"
if ($existe) { throw "Ya existe la base '$db'. Revísela y elimínela antes de repetir." }
# Contraseña aleatoria de un solo uso para los usuarios de la copia.
$env:CARGA_CLAVE = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
try {
    docker exec flota-db sh -c "createdb -U postgres -O odoo $db && pg_dump -U postgres odoo_flota | psql -U postgres -q -v ON_ERROR_STOP=1 -d $db >/dev/null && psql -U postgres -q -d $db -c 'update ir_cron set active=false'"
    if ($LASTEXITCODE) { throw 'Falló la copia' }
    docker exec flota-odoo cp -a /var/lib/odoo/filestore/odoo_flota "/var/lib/odoo/filestore/$db"
    docker exec flota-odoo /entrypoint.sh odoo -d $db -u fleet_traccar,fleet_rutas --stop-after-init --no-http --max-cron-threads=0 --log-level=error
    if ($LASTEXITCODE) { throw 'Falló la actualización de módulos' }
    @'
import json, os
clave = os.environ['CARGA_CLAVE']
Usuarios = env['res.users'].with_context(no_reset_password=True)
admin = Usuarios.create({'name': 'Carga admin', 'login': 'carga_admin', 'password': clave, 'groups_id': [(6, 0, [
    env.ref('base.group_user').id, env.ref('fleet_rutas.group_fleet_admin').id])]})
rider = Usuarios.create({'name': 'Carga pasajero', 'login': 'carga_pasajero', 'password': clave, 'groups_id': [(6, 0, [
    env.ref('base.group_portal').id, env.ref('fleet_rutas.group_mobile_user').id])]})
# Reportes es solo del conductor: en la copia recibe los recorridos reales.
driver = Usuarios.create({'name': 'Carga conductor', 'login': 'carga_conductor', 'password': clave, 'groups_id': [(6, 0, [
    env.ref('base.group_portal').id, env.ref('fleet_rutas.group_mobile_driver').id])]})
env.cr.execute('UPDATE fleet_recorrido SET conductor_id = %s WHERE simulado IS NOT TRUE', [driver.id])
rutas = env['fleet.ruta'].search([])
rutas.write({'publicada_app': True, 'mobile_user_ids': [(4, rider.id)]})
env.cr.commit()
with open('/tmp/carga_cred.json', 'w') as f:
    json.dump({'db': env.cr.dbname, 'admin': 'carga_admin', 'rider': 'carga_pasajero', 'driver': 'carga_conductor',
               'password': clave}, f)
'@ | docker exec -i -e CARGA_CLAVE flota-odoo /entrypoint.sh odoo shell -d $db --no-http --max-cron-threads=0 --log-level=error
    if ($LASTEXITCODE) { throw 'Falló la creación de usuarios' }
    docker exec -d flota-odoo /entrypoint.sh odoo -d $db "--db-filter=^$db`$" --http-port=8079 --longpolling-port=8078 --max-cron-threads=0 --log-level=critical
    $salidaCarga = docker exec flota-odoo python3 /scripts/pruebas/carga.py 2>&1
    $r = $salidaCarga | Where-Object { "$_" -like 'RESULT:*' } | Select-Object -Last 1
    if (-not $r) { $salidaCarga | Select-Object -Last 30; throw 'Sin resultado' }
    $json = "$r".Substring(7)
    if ($Salida) { $json | Set-Content -Encoding utf8NoBOM $Salida }
    $o = $json | ConvertFrom-Json
    $o.casos | Format-Table operacion, usuarios, fallos, p50_ms, p95_ms, max_ms, por_segundo, ok -AutoSize | Out-String -Width 200
    "$($o.aprobadas) de $($o.total) correctas"
}
finally {
    Remove-Item Env:CARGA_CLAVE
    Stop-ServidorTemporal
    Start-Sleep -Seconds 3
    docker exec flota-odoo rm -f /tmp/carga_cred.json
    docker exec flota-db dropdb -U postgres --if-exists --force $db
    docker exec flota-odoo rm -rf "/var/lib/odoo/filestore/$db"
}
