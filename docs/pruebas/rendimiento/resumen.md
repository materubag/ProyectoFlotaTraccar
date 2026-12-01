# Resultados de la línea base

Generado por `scripts/linea_base/resumen.py`. Todos los escenarios y volúmenes son **simulados**.

## 1. Detección de incidencias

| ID | Escenario | Esperado | Obtenido | Antes del cierre | VP | FP | FN |
|---|---|---|---|---|--:|--:|--:|
| E01 | Puntual sobre vía recta | — | — | — | 0 | 0 | 0 |
| E02 | Puntual sobre vía real curva (250 m de la recta) | — | — | — | 0 | 0 | 0 |
| E03 | Llegada 8 min tarde a la parada 3 | retraso×1 | retraso×1 | retraso×1 | 1 | 0 | 0 |
| E04 | Llegada 4 min tarde (dentro de tolerancia) | — | — | — | 0 | 0 | 0 |
| E05 | Parada 3 omitida (pasa a 80 m) | parada_omitida×1 | parada_omitida×1 | parada_omitida×1 | 1 | 0 | 0 |
| E06 | Un desvío real de 300 m | desviacion×1 | desviacion×1 | desviacion×1 | 1 | 0 | 0 |
| E07 | Dos desvíos reales separados | desviacion×2 | desviacion×2 | desviacion×2 | 2 | 0 | 0 |
| E08 | Un único punto GPS erróneo a 150 m | — | — | — | 0 | 0 | 0 |
| E09 | Pérdida de señal de 240 s | senal_perdida×1 | senal_perdida×1 | senal_perdida×1 | 1 | 0 | 0 |
| E10 | Recorrido termina en la parada 2 | incompleto×1, parada_omitida×2 | incompleto×1, parada_omitida×2 | — | 3 | 0 | 0 |
| E11 | Detenido en curso, 9 min sin llegar a la parada 2 | retraso×1 | retraso×1 | retraso×1 | 1 | 0 | 0 |

| Tipo | VP | FP | FN | Precisión | Exhaustividad |
|---|--:|--:|--:|--:|--:|
| desviacion | 3 | 0 | 0 | 100.0 % | 100.0 % |
| incompleto | 1 | 0 | 0 | 100.0 % | 100.0 % |
| parada_omitida | 3 | 0 | 0 | 100.0 % | 100.0 % |
| retraso | 2 | 0 | 0 | 100.0 % | 100.0 % |
| senal_perdida | 1 | 0 | 0 | 100.0 % | 100.0 % |
| **Total** | 10 | 0 | 0 | **100.0 %** | **100.0 %** |

- Escenarios con resultado exacto: 11 de 11 (100.0 %).
- Eventos esperados ya registrados con el recorrido en curso: 7 de 10 (70.0 %).

### Métricas calculadas por el sistema en cada escenario cerrado

| ID | Cumplimiento | Puntualidad | Paradas | Desviación | Integridad GPS |
|---|--:|--:|--:|--:|--:|
| E01 | 100 | 100 | 100 | 0.0 | 100.0 |
| E02 | 100 | 100 | 100 | 0.0 | 100.0 |
| E03 | 100 | 75 | 100 | 0.0 | 100.0 |
| E04 | 100 | 100 | 100 | 0.0 | 100.0 |
| E05 | 0 | 75 | 75 | 0.0 | 100.0 |
| E06 | 0 | 100 | 100 | 18.0 | 100.0 |
| E07 | 0 | 100 | 100 | 36.1 | 100.0 |
| E08 | 100 | 100 | 100 | 1.6 | 100.0 |
| E09 | 100 | 100 | 100 | 0.0 | 73.3 |
| E10 | 0 | 50 | 50 | 0.0 | 100.0 |

## 2. Defectos reproducidos

| Comprobación | Resultado |
|---|---|
| H07_ruta_de_recorrido_en_curso_modificable | `False` |
| H08_editar_ruta_con_historial_falla | `False` |
| H09_bus_sendone_existe | `False` |
| H06_secreto_webhook_configurado | `True` |
| Webhook sin token (copia con módulos actualizados) | HTTP 401 |

## 3. Rendimiento (ms)

Odoo temporal en el mismo equipo; no incluye red externa ni dibujo en el navegador.

| Operación | Posiciones | n | p50 | p95 |
|---|--:|--:|--:|--:|
| Consultas del dashboard | todas | 20 | 58 | 64 |
| Calcular métricas (servidor) | 100 | 10 | 15 | 19 |
| Ingerir 1 posición (servidor) | 100 | 20 | 13 | 16 |
| Página de mapa | 100 | 20 | 16 | 17 |
| Datos de repetición | 100 | 20 | 17 | 17 |
| Historial completo (RPC) | 100 | 20 | 11 | 11 |
| Calcular métricas (servidor) | 1000 | 10 | 83 | 90 |
| Ingerir 1 posición (servidor) | 1000 | 20 | 27 | 28 |
| Página de mapa | 1000 | 20 | 32 | 35 |
| Datos de repetición | 1000 | 20 | 39 | 43 |
| Historial completo (RPC) | 1000 | 20 | 32 | 46 |
| Calcular métricas (servidor) | 10000 | 10 | 835 | 1074 |
| Ingerir 1 posición (servidor) | 10000 | 20 | 189 | 208 |
| Página de mapa | 10000 | 20 | 244 | 287 |
| Datos de repetición | 10000 | 20 | 270 | 305 |
| Historial completo (RPC) | 10000 | 20 | 261 | 277 |

## Completitud Traccar → Odoo

135 de 1655 posiciones almacenadas en Traccar están en Odoo (8.2 %).

## 4. Datos en la base del proyecto (solo lectura)

```json
{
 "modulos": {
  "portal": "installed 16.0.1.0",
  "fleet_rutas": "installed 16.0.2.3.0",
  "fleet_traccar": "installed 16.0.1.0.0",
  "fleet_reports": "installed 16.0.1.0.0"
 },
 "vehiculos": 8,
 "rutas": 8,
 "paradas": 32,
 "recorridos": [
  {
   "estado": "completado",
   "simulado": true,
   "n": 3
  },
  {
   "estado": "con_incidencias",
   "simulado": false,
   "n": 2
  },
  {
   "estado": "con_incidencias",
   "simulado": true,
   "n": 9
  },
  {
   "estado": "en_curso",
   "simulado": true,
   "n": 1
  },
  {
   "estado": "programado",
   "simulado": false,
   "n": 2
  },
  {
   "estado": "programado",
   "simulado": true,
   "n": 2
  }
 ],
 "posiciones": [
  {
   "fuente": "simulado",
   "n": 736,
   "con_snapshot": 0,
   "con_recorrido": 736
  },
  {
   "fuente": "traccar",
   "n": 1081,
   "con_snapshot": 1081,
   "con_recorrido": 6
  }
 ],
 "ids_traccar_duplicados": 0,
 "incidencias": {
  "novedad": 1,
  "incompleto": 5,
  "parada_omitida": 9,
  "desviacion": 7,
  "senal_perdida": 5,
  "retraso": 20
 },
 "incidencias_validadas": 0,
 "metricas": {
  "n": 14,
  "n_reales": 2,
  "cumplimiento": 42.86,
  "puntualidad": 58.93,
  "retraso_min": 1.63,
  "paradas": 80.36,
  "desviacion": 13.6,
  "dif_distancia_km": 0.095,
  "duracion_min": 25.93,
  "incidencias_h": 13.29,
  "integridad": 83.24,
  "con_exactitud": 1,
  "con_deteccion": 0
 },
 "sync": {
  "completado": 2330,
  "error": 11
 }
}
```

## 5. Distancia entre paradas

| Ruta | Estimada guardada (km) | Haversine (km) | Geodésica WGS84 (km) | Haversine − geodésica |
|---|--:|--:|--:|--:|
| [DEMO] Ficoa - UTA | 2.753 | 2.753 | 2.743 | +0.37 % |
| [DEMO] Centro - UTA | 2.582 | 2.582 | 2.570 | +0.49 % |
| [DEMO] Huachi - UTA | 2.388 | 2.388 | 2.378 | +0.41 % |
| Ruta D | 2.143 | 2.143 | 2.139 | +0.21 % |
| Ruta de prueba | 5.765 | 4.094 | 4.080 | +0.35 % |
| ruta nueva | 2.499 | 2.336 | 2.329 | +0.30 % |
| Ruta D | 2.042 | 1.870 | 1.863 | +0.36 % |
| Nueva ruta | 0.827 | 0.827 | 0.824 | +0.36 % |

Falta la referencia vial (distancia real por calles): medirla en campo o con un trazado.

## 6. Código

| Indicador | Valor |
|---|---|
| Pruebas aprobadas / fallidas / omitidas | 575 / 0 / 0 |
| Archivos de prueba que no cargaron | ninguno |
| Líneas Python (SLOC, sin pruebas) | 7388 |
| Líneas no vacías JS / CSS / XML | 5997 / 3092 / 1968 |
| Cobertura de líneas Python (aproximada, trazador propio) | 96.5 % (6324 de 6555) |
| Funciones / complejidad ciclomática media | 334 / 6.15 |
| Funciones con complejidad > 15 | 22 |

| Función compleja | Archivo | CC |
|---|---|--:|
| quality_drawing | `addons/fleet_rutas/controllers/quality_pdf.py:9` | 84 |
| FleetMapa.importar_ruta | `addons/fleet_rutas/controllers/mapa.py:102` | 62 |
| chart_drawing | `addons/fleet_rutas/controllers/analytics_pdf.py:49` | 43 |
| FleetRecorridoAsignacion.programar_horario | `addons/fleet_rutas/models/fleet_asignacion.py:74` | 43 |
| render_analysis | `addons/fleet_rutas/controllers/analytics_pdf.py:150` | 41 |
| FleetRecorridoLlegadas.estimar_llegadas | `addons/fleet_rutas/models/fleet_eta.py:31` | 40 |
| FleetMetricasRecorrido.calcular_para_recorrido | `addons/fleet_rutas/models/fleet_metricas.py:167` | 34 |
| FleetMapa.crear_ruta | `addons/fleet_rutas/controllers/mapa.py:410` | 33 |
| FleetTraccarSync.sincronizar_dispositivos | `addons/fleet_rutas/models/fleet_traccar_sync.py:700` | 29 |
| TraccarWebhookController._process_single_position | `addons/fleet_rutas/controllers/traccar_webhook.py:225` | 25 |
| FleetPosicionGps._verificar_paradas | `addons/fleet_rutas/models/fleet_posicion_gps.py:272` | 24 |
| FleetMobileReports._report | `addons/fleet_rutas/models/fleet_mobile_reports.py:71` | 22 |
| FleetTraccarSync.sincronizar_historial | `addons/fleet_rutas/models/fleet_traccar_sync.py:460` | 22 |
| leer_cuentas | `addons/fleet_rutas/models/fleet_alta_reglas.py:33` | 20 |
| calcular_metricas_recorrido | `addons/fleet_rutas/models/fleet_algoritmos.py:669` | 19 |
| FleetTraccarSync._procesar_posicion_ultima | `addons/fleet_rutas/models/fleet_traccar_sync.py:370` | 19 |
| FleetMapa.exportar_ruta | `addons/fleet_rutas/controllers/mapa.py:27` | 18 |
| report_summary | `addons/fleet_rutas/models/fleet_mobile_reports.py:18` | 17 |
| FleetTraccarSync.sincronizar_ultima_posicion | `addons/fleet_rutas/models/fleet_traccar_sync.py:228` | 17 |
| reports_pdf | `addons/fleet_rutas/controllers/reports_pdf.py:119` | 16 |
| TraccarWebhookController._process_positions | `addons/fleet_rutas/controllers/traccar_webhook.py:134` | 16 |
| ajustar_paradas_a_calzada | `addons/fleet_rutas/models/fleet_trazado.py:34` | 16 |
