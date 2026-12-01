# Informe de pruebas

Generado por `python scripts/calidad/evidencias.py` el 30/11/2026 18:35. Commit base `e363e87` con cambios locales. Python 3.14.3 en Windows.

## Resumen

| Tipo de prueba | Resultado | Estado | Evidencia |
|---|---|---|---|
| Unitarias (caja blanca) | 575 de 575 | Aprobado | [unitarias.xml](unitarias.xml), [registro](registros/unitarias.txt) |
| Caja negra | 44 de 44 | Aprobado | [matriz](matriz_caja_negra.md) |
| Lógica JavaScript | 6 de 6 archivos de prueba | Aprobado | [registro](registros/javascript.txt) |
| Integración (Odoo y PostgreSQL reales) | 13 de 13 conjuntos; 230 de 230 casos verificados | Aprobado | [carpeta](integracion/) |
| Rendimiento: carga concurrente | 12 de 12 dentro del límite | Aprobado | [carga.json](rendimiento/carga.json) |
| Rendimiento: volumen de datos | ver tabla | Aprobado | [carpeta](rendimiento/) |
| Sistema de extremo a extremo (pantallas) | 76 capturas, 5 errores | **FALLÓ** | [capturas](ui/) |

## Cobertura (caja blanca)

| Código | Líneas | Ramas / funciones |
|---|---|---|
| Python (coverage.py, tres módulos) | **97.7 %** (4583 de 4692) | ramas **92.7 %** (1314 de 1418) |
| JavaScript de lógica (8 módulos) | **98.9 %** (803 de 812) | funciones 98 % |

Cobertura combinada Python (líneas y ramas): **96.5 %**. Informe navegable en `cobertura_python_html/index.html`.

No se miden con Node 19 archivos de interfaz (componentes y pantallas); se comprueban con el recorrido de pantallas.

### Módulos Python con menor cobertura

| Archivo | Cobertura |
|---|--:|
| `addons/fleet_rutas/services/__init__.py` | 0.0 % |
| `addons/fleet_rutas/controllers/trazado.py` | 89.5 % |
| `addons/fleet_rutas/models/fleet_metricas.py` | 90.3 % |
| `addons/fleet_rutas/models/fleet_mobile_parada.py` | 90.5 % |
| `addons/fleet_rutas/models/fleet_traccar_sync.py` | 91.9 % |
| `addons/fleet_rutas/models/fleet_algoritmos.py` | 93.3 % |
| `addons/fleet_rutas/models/fleet_eta.py` | 93.5 % |
| `addons/fleet_rutas/models/fleet_posicion_gps.py` | 94.0 % |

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
| `test_app_http.py` | 51 | 51 |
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
| `test_programacion.py` | 22 | 22 |
| `test_reglas_desvio.py` | 9 | 9 |
| `test_reportes_modelo.py` | 12 | 12 |
| `test_revision_pdf.py` | 12 | 12 |
| `test_rutas_modelo.py` | 8 | 8 |
| `test_seguimiento.py` | 23 | 23 |
| `test_sincronizacion.py` | 21 | 21 |
| `test_traccar_cliente.py` | 27 | 27 |
| `test_trazado.py` | 15 | 15 |
| `test_unicos.py` | 6 | 6 |
| `test_webhook.py` | 23 | 23 |

## Integración

Cada conjunto copia la base, actualiza los módulos, ejecuta y elimina la copia.

| Conjunto | Qué comprueba | Casos | Tiempo (s) | Estado |
|---|---|--:|--:|---|
| `prueba_app` | Aplicación móvil: permisos, rutas, conductor y cuentas | 95/95 | 35.6 | Aprobado |
| `prueba_asignaciones` | Programación de recorridos y cruces de horario | 31/31 | 29.9 | Aprobado |
| `prueba_automatico` | Inicio y cierre automáticos | por código de salida | 41.3 | Aprobado |
| `prueba_dispositivos` | Alta de dispositivos desde Traccar | 16/16 | 29.7 | Aprobado |
| `prueba_editar_ruta` | Edición de rutas con historial | 17/17 | 30.5 | Aprobado |
| `prueba_eta` | Estimación de llegada | 12/12 | 33.0 | Aprobado |
| `prueba_lejanas` | Parada elegida y avisos | por código de salida | 34.1 | Aprobado |
| `prueba_paso` | Paso por paradas entre lecturas | por código de salida | 30.2 | Aprobado |
| `prueba_posiciones` | Posiciones duplicadas y tardías | 13/13 | 28.8 | Aprobado |
| `prueba_reglas` | Reglas de desvío y retraso | 17/17 | 44.6 | Aprobado |
| `prueba_reportes` | Reportes personales: ORM y sesiones HTTP | por código de salida | 39.5 | Aprobado |
| `prueba_trazado` | Trazado de la ruta | 15/15 | 40.8 | Aprobado |
| `prueba_unicos` | Datos únicos, vehículo sin conductor y PDF | 14/14 | 29.7 | Aprobado |

## Rendimiento

### Carga concurrente

Criterio fijado de antemano: ningún fallo y percentil 95 bajo el límite. 100 peticiones por fila, Odoo y cliente en el mismo equipo (sin red externa ni dibujo en el navegador).

| Operación | Usuarios | Fallos | p50 (ms) | p95 (ms) | Límite p95 | Peticiones/s | Estado |
|---|--:|--:|--:|--:|--:|--:|---|
| Indicadores (métricas por RPC) | 1 | 0 | 8.4 | 15.0 | 3000 | 103.9 | Aprobado |
| Indicadores (métricas por RPC) | 10 | 0 | 62.1 | 96.2 | 3000 | 150.6 | Aprobado |
| Indicadores (métricas por RPC) | 25 | 0 | 163.7 | 273.6 | 3000 | 128.8 | Aprobado |
| Monitoreo: vehículos en vivo | 1 | 0 | 16.1 | 19.3 | 3000 | 60.5 | Aprobado |
| Monitoreo: vehículos en vivo | 10 | 0 | 115.6 | 138.4 | 3000 | 84.3 | Aprobado |
| Monitoreo: vehículos en vivo | 25 | 0 | 301.0 | 372.0 | 3000 | 77.9 | Aprobado |
| App: estado del pasajero | 1 | 0 | 22.9 | 25.0 | 3000 | 43.3 | Aprobado |
| App: estado del pasajero | 10 | 0 | 173.1 | 203.3 | 3000 | 56.3 | Aprobado |
| App: estado del pasajero | 25 | 0 | 542.2 | 732.2 | 3000 | 44.9 | Aprobado |
| App: reportes personales | 1 | 0 | 18.0 | 22.3 | 4000 | 53.9 | Aprobado |
| App: reportes personales | 10 | 0 | 123.6 | 196.4 | 4000 | 72.9 | Aprobado |
| App: reportes personales | 25 | 0 | 281.7 | 358.7 | 4000 | 85.0 | Aprobado |

### Volumen de datos (20 repeticiones, un usuario)

| Operación | Mediana (ms) | p95 (ms) |
|---|--:|--:|
| `dashboard` | 58 | 64 |
| `mapa_100` | 16 | 18 |
| `repeticion_100` | 17 | 19 |
| `historial_completo_100` | 11 | 11 |
| `mapa_1000` | 32 | 35 |
| `repeticion_1000` | 39 | 46 |
| `historial_completo_1000` | 32 | 49 |
| `mapa_10000` | 248 | 287 |
| `repeticion_10000` | 270 | 328 |
| `historial_completo_10000` | 261 | 283 |

## Fallos

- pantallas: {'pantalla': 'asignaciones', 'error': 'No confirmó el guardado'}
- pantallas: {'pantalla': 'asignaciones', 'error': 'No avisó del cruce de horario'}
- pantallas: {'pantalla': '07c_asignacion_cruce', 'error': 'No se encontró .as .fleet_route_item Programado'}
- pantallas: {'pantalla': '07c_asignacion_cruce', 'error': 'No se encontró .as .fleet_route_summary_actions button Anular'}
- pantallas: {'pantalla': '07d_asignacion_confirmar', 'error': 'No se encontró .as .fleet_route_summary_actions button Conservar'}

## Alcance y límites

- Las unitarias usan un doble de Odoo en memoria; el comportamiento con ORM, permisos y SQL reales se comprueba en integración.
- El rendimiento se mide en un solo equipo: sirve para comparar versiones, no para garantizar tiempos en producción.
- No se prueban teléfonos físicos ni el envío real de notificaciones Web Push.
