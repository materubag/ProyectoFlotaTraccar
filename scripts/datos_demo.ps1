# Datos de demostración (simulados). Uso desde la raíz del proyecto:
#   .\scripts\datos_demo.ps1 crear | vivo | borrar | estado
param(
    [ValidateSet('crear', 'vivo', 'borrar', 'estado')][string]$Accion = 'estado',
    [int]$Dias = 21,
    [int]$Minutos = 20,
    [string]$Base = ''
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
if (-not $Base -and (Test-Path .env)) {
    $linea = Get-Content .env | Where-Object { $_ -match '^ODOO_DB_NAME=' } | Select-Object -First 1
    if ($linea) { $Base = ($linea -split '=', 2)[1].Trim() }
}
if (-not $Base) { $Base = 'odoo_flota' }
Write-Host ">>> Datos de demostración: $Accion en la base $Base" -ForegroundColor Cyan
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$correcto = $false
Get-Content -Raw -Encoding utf8 "$PSScriptRoot/datos_demo.py" |
    docker compose exec -T -e "DEMO_ACCION=$Accion" -e "DEMO_DIAS=$Dias" -e "DEMO_MINUTOS=$Minutos" `
        -e "DEMO_CLAVE=$env:DEMO_CLAVE" -e PYTHONUNBUFFERED=1 `
        odoo /entrypoint.sh odoo shell -d $Base --no-http --max-cron-threads=0 --log-level=error |
    ForEach-Object { if ("$_" -eq 'DEMO_OK') { $correcto = $true } else { $_ } }
if (-not $correcto) { throw 'La acción no se completó.' }
