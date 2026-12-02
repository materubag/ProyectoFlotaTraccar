# Informe de pruebas

Generado por `python scripts/calidad/evidencias.py` el 30/11/2026 23:20. Commit base `d5e61ca` con cambios locales. Python 3.14.3 en Windows.

## Resumen

| Tipo de prueba | Resultado | Estado | Evidencia |
|---|---|---|---|
| Unitarias (caja blanca) | 593 de 593 | Aprobado | [unitarias.xml](unitarias.xml), [registro](registros/unitarias.txt) |
| Caja negra | 44 de 44 | Aprobado | [matriz](matriz_caja_negra.md) |
| Lógica JavaScript | 11 de 11 archivos de prueba | Aprobado | [registro](registros/javascript.txt) |
| Integración (Odoo y PostgreSQL reales) | 13 de 13 conjuntos; 281 de 281 casos verificados | Aprobado | [carpeta](integracion/) |
| Rendimiento: carga concurrente | 12 de 12 dentro del límite | Aprobado | [carga.json](rendimiento/carga.json) |
| Rendimiento: volumen de datos | ver tabla | Aprobado | [carpeta](rendimiento/) |
| Sistema de extremo a extremo (pantallas) | 74 capturas, 0 errores | Aprobado | [capturas](ui/) |

## Cobertura (caja blanca)

| Código | Líneas | Ramas / funciones |
|---|---|---|
| Python (coverage.py, tres módulos) | **97.4 %** (4853 de 4980) | ramas **91.9 %** (1346 de 1464) |
| JavaScript de lógica (31 módulos) | **99.5 %** (5232 de 5257) | funciones 98.3 % |

Cobertura combinada Python (líneas y ramas): **96.2 %**. Informe navegable en `cobertura_python_html/index.html`.

No se miden con Node 0 archivos de interfaz (componentes y pantallas); se comprueban con el recorrido de pantallas.

### Módulos Python con menor cobertura

| Archivo | Cobertura |
|---|--:|
| `addons/fleet_rutas/services/__init__.py` | 0.0 % |
| `addons/fleet_rutas/models/fleet_idioma.py` | 79.2 % |
| `addons/fleet_rutas/controllers/trazado.py` | 89.5 % |
| `addons/fleet_rutas/models/fleet_metricas.py` | 90.3 % |
| `addons/fleet_rutas/models/fleet_mobile_parada.py` | 90.7 % |
| `addons/fleet_rutas/models/fleet_traccar_sync.py` | 91.5 % |
| `addons/fleet_rutas/models/fleet_posicion_gps.py` | 92.2 % |
| `addons/fleet_rutas/models/fleet_eta.py` | 92.3 % |

## Pruebas unitarias por archivo

| Archivo | Aprobadas | Total |
|---|--:|--:|
| `TestCajaBlancaAlgoritmos.py` | 3 | 3 |
| `TestCajaNegraGeometria.py` | 3 | 3 |
| `TestCajaNegraHorariosYTolerancia.py` | 3 | 3 |
| `TestCajaNegraValidacionParadasYDesvios.py` | 4 | 4 |
| `TestIntegracionTraccarAPI.py` | 3 | 3 |
| `TestMetricasAgregadas.py` | 3 | 3 |
| `TestRendimientoYCarga.py` | 2 | 2 |
| `test_ajustes.py` | 10 | 10 |
| `test_alta.py` | 15 | 15 |
| `test_app_http.py` | 55 | 55 |
| `test_asignacion.py` | 5 | 5 |
| `test_audit_regressions.py` | 18 | 18 |
| `test_avisos_y_altas.py` | 17 | 17 |
| `test_caja_negra.py` | 44 | 44 |
| `test_ciclo_recorrido.py` | 24 | 24 |
| `test_conductor.py` | 18 | 18 |
| `test_cuentas_y_acceso.py` | 15 | 15 |
| `test_eta.py` | 6 | 6 |
| `test_mapa.py` | 37 | 37 |
| `test_mobile_boundaries.py` | 41 | 41 |
| `test_mobile_reports.py` | 11 | 11 |
| `test_modulos.py` | 20 | 20 |
| `test_paso.py` | 12 | 12 |
| `test_pdf.py` | 32 | 32 |
| `test_programacion.py` | 23 | 23 |
| `test_reglas_desvio.py` | 9 | 9 |
| `test_reportes_modelo.py` | 12 | 12 |
| `test_revision_pdf.py` | 12 | 12 |
| `test_rutas_modelo.py` | 8 | 8 |
| `test_seguimiento.py` | 23 | 23 |
| `test_sincronizacion.py` | 21 | 21 |
| `test_traccar_cliente.py` | 27 | 27 |
| `test_trazado.py` | 15 | 15 |
| `test_unicos.py` | 19 | 19 |
| `test_webhook.py` | 23 | 23 |

## Integración

Cada conjunto copia la base, actualiza los módulos, ejecuta y elimina la copia.

| Conjunto | Qué comprueba | Casos | Tiempo (s) | Estado |
|---|---|--:|--:|---|
| `prueba_app` | Aplicación móvil: permisos, rutas, conductor y cuentas | 95/95 | 36.6 | Aprobado |
| `prueba_asignaciones` | Programación de recorridos y cruces de horario | 31/31 | 29.4 | Aprobado |
| `prueba_automatico` | Inicio y cierre automáticos | 26/26 | 40.7 | Aprobado |
| `prueba_dispositivos` | Alta de dispositivos desde Traccar | 16/16 | 29.3 | Aprobado |
| `prueba_editar_ruta` | Edición de rutas con historial | 17/17 | 29.6 | Aprobado |
| `prueba_eta` | Estimación de llegada | 12/12 | 32.3 | Aprobado |
| `prueba_lejanas` | Parada elegida y avisos | 7/7 | 32.5 | Aprobado |
| `prueba_paso` | Paso por paradas entre lecturas | 16/16 | 29.9 | Aprobado |
| `prueba_posiciones` | Posiciones duplicadas y tardías | 13/13 | 29.5 | Aprobado |
| `prueba_reglas` | Reglas de desvío y retraso | 17/17 | 45.7 | Aprobado |
| `prueba_reportes` | Reportes personales: ORM y sesiones HTTP | por código de salida | 40.2 | Aprobado |
| `prueba_trazado` | Trazado de la ruta | 15/15 | 41.2 | Aprobado |
| `prueba_unicos` | Datos únicos, vehículo sin conductor y PDF | 16/16 | 29.6 | Aprobado |

## Rendimiento

### Carga concurrente

Criterio fijado de antemano: ningún fallo y percentil 95 bajo el límite. 100 peticiones por fila, Odoo y cliente en el mismo equipo (sin red externa ni dibujo en el navegador).

| Operación | Usuarios | Fallos | p50 (ms) | p95 (ms) | Límite p95 | Peticiones/s | Estado |
|---|--:|--:|--:|--:|--:|--:|---|
| Indicadores (m├⌐tricas por RPC) | 1 | 0 | 8.0 | 9.5 | 3000 | 122.1 | Aprobado |
| Indicadores (m├⌐tricas por RPC) | 10 | 0 | 60.1 | 89.8 | 3000 | 155.6 | Aprobado |
| Indicadores (m├⌐tricas por RPC) | 25 | 0 | 155.5 | 225.3 | 3000 | 145.1 | Aprobado |
| Monitoreo: veh├¡culos en vivo | 1 | 0 | 15.3 | 18.6 | 3000 | 63.1 | Aprobado |
| Monitoreo: veh├¡culos en vivo | 10 | 0 | 120.8 | 201.6 | 3000 | 73.2 | Aprobado |
| Monitoreo: veh├¡culos en vivo | 25 | 0 | 323.3 | 389.1 | 3000 | 73.2 | Aprobado |
| App: estado del pasajero | 1 | 0 | 22.7 | 25.2 | 3000 | 43.4 | Aprobado |
| App: estado del pasajero | 10 | 0 | 170.5 | 206.0 | 3000 | 57.4 | Aprobado |
| App: estado del pasajero | 25 | 0 | 449.5 | 581.9 | 3000 | 52.3 | Aprobado |
| App: reportes del conductor | 1 | 0 | 14.6 | 16.9 | 4000 | 64.9 | Aprobado |
| App: reportes del conductor | 10 | 0 | 108.9 | 125.4 | 4000 | 89.3 | Aprobado |
| App: reportes del conductor | 25 | 0 | 266.9 | 303.1 | 4000 | 90.5 | Aprobado |

### Volumen de datos (20 repeticiones, un usuario)

| Operación | Mediana (ms) | p95 (ms) |
|---|--:|--:|
| `dashboard` | 58 | 64 |
| `mapa_100` | 16 | 19 |
| `repeticion_100` | 17 | 18 |
| `historial_completo_100` | 10 | 12 |
| `mapa_1000` | 32 | 33 |
| `repeticion_1000` | 38 | 41 |
| `historial_completo_1000` | 30 | 33 |
| `mapa_10000` | 267 | 350 |
| `repeticion_10000` | 274 | 363 |
| `historial_completo_10000` | 271 | 288 |

## Fallos

Ninguno en esta ejecución.

La carga concurrente se repitió por separado tras adaptar el escenario de reportes al rol de conductor.

## Alcance y límites

- Las unitarias usan un doble de Odoo en memoria; el comportamiento con ORM, permisos y SQL reales se comprueba en integración.
- El rendimiento se mide en un solo equipo: sirve para comparar versiones, no para garantizar tiempos en producción.
- No se prueban teléfonos físicos ni el envío real de notificaciones Web Push.
