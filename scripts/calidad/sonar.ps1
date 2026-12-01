# Analiza el código con SonarQube y guarda los resultados (sin el token).
# Uso desde la raíz:  .\scripts\calidad\sonar.ps1
# El token se crea en SonarQube (Mi cuenta > Seguridad) y se pide aquí, oculto.
param(
    [string]$Url = 'http://localhost:9500',
    [string]$Salida = 'docs/mejora_continua/medicion_final'
)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path "$PSScriptRoot/../..")
$proyecto = 'fleet-rutas-transporte-universitario'
$token = $env:SONAR_TOKEN
if (-not $token) {
    $seguro = Read-Host 'Token de SonarQube' -AsSecureString
    $token = [Net.NetworkCredential]::new('', $seguro).Password
}
if (-not $token) { throw 'Se necesita un token.' }
$cabecera = @{ Authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${token}:")) }
function Get-Sonar($ruta) { Invoke-RestMethod "$Url/$ruta" -Headers $cabecera }

# Cobertura y resultado de pruebas que lee el analizador.
$env:LB_SALIDA = Split-Path -Leaf $Salida   # no pisar la línea base
python scripts/linea_base/calidad_codigo.py | Out-Null
Remove-Item Env:LB_SALIDA
python -m pytest addons/fleet_rutas/tests -q --import-mode=importlib -p no:cacheprovider --junitxml=pytest-report.xml `
    --cov --cov-config=.coveragerc --cov-report=xml:coverage.xml | Select-Object -Last 1
node scripts/calidad/cobertura_js.mjs docs/pruebas | Select-Object -Last 3

$anterior = $env:SONAR_TOKEN
try {
    $env:SONAR_TOKEN = $token
    sonar-scanner "-Dsonar.host.url=$Url"
    if ($LASTEXITCODE) { throw 'Falló el análisis.' }
}
finally { $env:SONAR_TOKEN = $anterior }

$tarea = (Get-Content .scannerwork/report-task.txt | Where-Object { $_ -like 'ceTaskId=*' }) -replace '^ceTaskId=', ''
do { Start-Sleep 3; $estado = (Get-Sonar "api/ce/task?id=$tarea").task.status } while ($estado -in 'PENDING', 'IN_PROGRESS')
if ($estado -ne 'SUCCESS') { throw "El servidor no procesó el análisis: $estado" }

$metricas = 'ncloc,coverage,lines_to_cover,duplicated_lines_density,lines,bugs,vulnerabilities,code_smells,' +
    'reliability_rating,security_rating,sqale_rating,security_hotspots,sqale_index,complexity,cognitive_complexity,' +
    'software_quality_security_issues,software_quality_reliability_issues,software_quality_maintainability_issues,' +
    'software_quality_security_rating,software_quality_reliability_rating,software_quality_maintainability_rating,tests'
$disponibles = (Get-Sonar 'api/metrics/search?ps=500').metrics.key
$claves = ($metricas -split ',' | Where-Object { $_ -in $disponibles }) -join ','
$resultado = [ordered]@{
    fecha      = (Get-Date -Format s)
    commit     = (git rev-parse --short HEAD)
    medidas    = (Get-Sonar "api/measures/component?component=$proyecto&metricKeys=$claves").component.measures
    puerta     = (Get-Sonar "api/qualitygates/project_status?projectKey=$proyecto").projectStatus
    incidencias = (Get-Sonar "api/issues/search?componentKeys=$proyecto&resolved=false&ps=500").issues |
        Select-Object rule, severity, type, component, line, message, impacts
    hotspots   = (Get-Sonar "api/hotspots/search?projectKey=$proyecto&ps=500").hotspots |
        Select-Object securityCategory, vulnerabilityProbability, component, line, message, status
}
New-Item -ItemType Directory -Force $Salida | Out-Null
$resultado | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8NoBOM "$Salida/sonarqube.json"
Write-Host "Listo: $Salida/sonarqube.json  y  $Url/dashboard?id=$proyecto" -ForegroundColor Green
