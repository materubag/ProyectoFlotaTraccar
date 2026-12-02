# Informe de mejora continua

**Proyecto:** Sistema de Monitoreo y Evaluación de Rutas de Transporte Universitario (Odoo 16 + Traccar)
**Asignatura:** Gestión de Calidad del Software
**Corte de la línea base:** 27/11/2026
**Estado:** fases Definir, Medir (línea base ejecutada, incluida SonarQube) y Analizar completadas; Mejorar y Controlar planificadas.

## 0. Alcance y fuentes

| Elemento | Referencia |
|---|---|
| Versión inicial (presentada) | `origin/develop`, commit `1aa8ea6`. La rama `develop` local está atrasada (`adeef6b`) |
| Versión actual | `feature/aplicacion_movil`, commit `abf90ba` (añade la PWA "Mi Ruta") |
| Requisitos | `proyectoFinal_GC.pdf`: actividades 1–10 y rúbrica |
| Voz del cliente | 6 observaciones del ingeniero en la presentación del avance |
| Método | Auditoría estática del código, documentos existentes y pruebas automatizadas |

**Verificado el 27/11/2026:** línea base ejecutada sobre el código de `abf90ba` en una copia temporal de la base (sección 2.3). 64 pruebas Pytest aprobadas; `test_revision_pdf.py` no se pudo cargar por falta de `pytz` en el Python local.

**No verificado:** interfaz en navegador, recorridos nuevos con teléfono y conectividad externa. La detección se midió con escenarios simulados.

> **Nota:** el informe PDCA anterior contenía cifras sin evidencia (14,8 % de pérdida, 1.250 eventos). Se retiró el 28/11/2026 y este informe lo reemplaza.

---

## 1. D — Definir

### 1.1 Problema
La versión inicial monitorea vehículos, pero no permite afirmar de forma objetiva y automática si un recorrido cumple ruta y horario, no informa al pasajero cuándo llegará el bus y presenta los indicadores repartidos y sin evidencia operativa suficiente.

### 1.2 SIPOC

| Proveedor | Entrada | Proceso | Salida | Cliente |
|---|---|---|---|---|
| Teléfono con Traccar Client | Posiciones GPS | Recibir (Traccar) → reenviar a Odoo → asociar a recorrido → aplicar reglas → calcular métricas | Incidencias, métricas, ETA, mapas | Administrador de flota, pasajero, docente evaluador |

### 1.3 Voz del cliente y características críticas (CTQ)
Las metas son propuestas del equipo y deben aprobarse antes de medir.

| ID | Observación | CTQ | Meta propuesta |
|---|---|---|---|
| O1 | Parte de cliente con ubicación y tiempo estimado de llegada | Error absoluto medio del ETA | ≤ 3 min |
| O2 | Incidencias automáticas (fuera de ruta, retraso, etc.) | Precisión y exhaustividad de detección; latencia | ≥ 90 % ambas; ≤ 2 min |
| O3 | Mejorar la interfaz de Odoo | Tareas completadas sin ayuda por usuarios de prueba | ≥ 90 % |
| O4 | Un solo dashboard | Pantallas necesarias para ver los indicadores obligatorios | 1 |
| O5 | Traccar dentro de Odoo | Acceso a Traccar sin salir de Odoo | Sí |
| O6 | Distancias más precisas | Error frente a una distancia de referencia medida | ≤ 2 % |

**Nota técnica sobre O6.** La distancia euclidiana sobre latitud/longitud **no** considera la forma de la Tierra. El código ya usa Haversine (esfera). Para considerar el elipsoide se usa la distancia geodésica WGS84 (Karney o Vincenty). Cerca del ecuador Haversine con R = 6371 km difiere alrededor de +0,56 % norte-sur y −0,11 % este-oeste. El error mayor del sistema es otro: la distancia y el corredor se calculan en **línea recta entre paradas**, no siguiendo las calles. Propuesta: geodésica entre puntos GPS y trazado vial (por ejemplo OSRM) para distancia estimada, corredor y ETA. Confirmar con el ingeniero a qué se refería.

---

## 2. M — Medir

### 2.1 Lista de verificación de cumplimiento (línea base, rama actual)
C = cumple en código/evidencia; P = parcial; N = no cumple; S = sin evidencia de ejecución.

| ID | Requisito | Est. | Falta |
|---|---|---|---|
| R01 | Requisitos RF/RNF con criterios | P | Ampliar: app cliente, ETA, reglas automáticas, metas medibles |
| R02 | Odoo 16 y módulo Fleet | C | Repetir capturas |
| R03 | Servidor Traccar | C | Repetir capturas |
| R04 | Traccar Client en teléfono | S | Estado al corte; evidencia del 28/11 en la sección 4 |
| R05 | Conectividad externa con datos móviles | S | Estado al corte; evidencia del 28/11 en la sección 4 |
| R06 | Asociar dispositivo y vehículo | C | |
| R07 | Última posición con fecha | C | |
| R08 | Historial de posiciones | C | |
| R09 | Información de recorridos en Odoo | C | |
| R10 | Mapa de posición y recorrido | C | |
| R11 | Sin duplicados; identificar datos desactualizados | C | |
| R12 | 2 vehículos, 3 rutas, 4 puntos, horarios | P | Demo ubicada en Quito (H13) |
| R13 | Asignación de ruta por fecha y hora | P | H07, H08 |
| R14 | Datos conservados por recorrido | C | |
| R15 | 10 recorridos documentados | N | Ejecutarlos |
| R16 | Detección de retrasos | P | Solo al llegar o cerrar (H02) |
| R17 | Puntos de control incumplidos | P | Solo al cerrar |
| R18 | Desviaciones respecto a corredor | P | H01, H04 |
| R19 | Recorridos incompletos | P | Cierre manual (H03) |
| R20 | Diferencia entre tiempo estimado y real | P | Hay métrica, falta regla de incidencia |
| R21 | Pérdida de señal | C | Cron cada 10 min |
| R22 | Tolerancias definidas y justificadas | P | Fijas en código y sin justificar |
| R23 | 8 métricas de transporte | P | H01, H10 |
| R24 | 4 métricas de calidad de software | P | H12 |
| R25 | Fórmula, fuente, unidad, resultado, interpretación | C | |
| R26 | Dashboard con comparación de rutas y períodos | P | H15 |
| R27 | Pruebas de caja negra | P | Sobre el sistema instalado |
| R28 | Pruebas de caja blanca | C | |
| R29 | Pruebas de integración | P | Mayormente simuladas |
| R30 | Rendimiento con distintos volúmenes | N | Estado previo a la medición; ahora hay una primera medida (2.3), falta la de extremo a extremo |
| R31 | Pruebas automatizadas | C | |
| R32 | Reporte SonarQube | N | Estado al corte; ya ejecutado (2.3), falta interpretar y corregir |
| R33 | Relación con ISO/IEC 25010 | P | Con resultados medidos |
| R34 | 10 o más casos de prueba documentados | C | Añadir casos nuevos |
| R35 | Mejora continua con antes/después | P | Este informe + mediciones |
| R36 | Arquitectura y modelo de datos | P | Diagrama ER y app cliente |
| O1 | App cliente con ETA | P | Hay PWA; falta ETA |
| O2 | Incidencias automáticas | P | H01–H05 |
| O3 | Mejora de interfaz Odoo | N | |
| O4 | Dashboard único | N | |
| O5 | Traccar dentro de Odoo | N | Solo hay Grafana embebido |
| O6 | Distancias más precisas | N | |

### 2.2 Nivel sigma de la línea base
- Oportunidades: 42. C = 14, P = 19, N = 7, S = 2.
- Defecto: todo ítem que no está en C. D = 28.
- Rendimiento = 14/42 = 33,3 %. **DPMO = 666.667**. **Nivel sigma ≈ 1,07** (con desplazamiento de 1,5σ).
- Meta final: máximo 2 ítems fuera de C → DPMO ≤ 47.619, ≈ 3,17σ.

Es un indicador de avance sobre una lista de verificación pequeña, no una capacidad estadística de proceso.

### 2.3 Línea base operativa (ANTES)
Resultados completos en [linea_base/resumen.md](linea_base/resumen.md). Reproducir con `pwsh scripts/linea_base/ejecutar.ps1`. Los resultados esperados se fijaron en `scripts/linea_base/escenarios.json` antes de ejecutar.

| Métrica | Línea base | Meta | Después |
|---|---|---|---|
| Precisión de incidencias (11 escenarios simulados) | 72,7 % (8 VP, 3 FP) | ≥ 90 % | |
| Exhaustividad | 80,0 % (2 FN) | ≥ 90 % | |
| Escenarios con resultado exacto | 6 de 11 (54,5 %) | 11 de 11 | |
| Eventos registrados antes de cerrar el recorrido | 4 de 10 (40 %)¹ | Retraso, desvío y señal en curso | |
| Falsos desvíos en escenarios normales | 2 de 4 (E02, E08) | 0 | |
| Posiciones de Traccar presentes en Odoo | 4 de 24 (16,7 %)² | ≥ 95 % | |
| Error de distancia estimada contra la vía real | Sin referencia; la guardada es exactamente la recta entre paradas | ≤ 2 % | |
| Haversine frente a geodésica WGS84 | +0,37 % a +0,49 % | Informativo | |
| p95 dashboard, solo consultas | 59 ms | ≤ 2 s | |
| p95 mapa: 100 / 1.000 / 10.000 posiciones | 17 / 42 / 281 ms | ≤ 2 s | |
| p95 cálculo de métricas | 17 / 83 / 556 ms | ≤ 2 s | |
| p95 ingerir una posición | 10 / 23 / 186 ms | Que no crezca con el historial | |
| Cobertura de líneas Python (aproximada³) | 8,2 % | ≥ 70 % en lógica propia | |
| Complejidad ciclomática | media 6,92; 12 funciones > 15; máxima 105 | ≤ 15 | |
| MAE del ETA | No existe ETA | ≤ 3 min | |
| SonarQube: seguridad (incidencias abiertas / calificación) | 12 / C | 0 / A | |
| SonarQube: fiabilidad | 11 / C | 0 críticas / A | |
| SonarQube: mantenibilidad | 157 / A | Reducir, mantener A | |
| SonarQube: cobertura (4,3 mil líneas por cubrir) | 7,1 % | ≥ 70 % en lógica propia | |
| SonarQube: duplicación (12 mil líneas) | 1,0 % | ≤ 3 % (cumple) | |
| SonarQube: Security Hotspots | 0 | 0 | |

1. La pérdida de señal se comprobó llamando al método del cron; en operación puede tardar hasta 10 min.
2. Datos reales del 17/11 comparados con la base actual. La causa probable es H06, pero no está demostrada: la base pudo configurarse o regenerarse después.
3. Trazador propio, no `coverage.py`. Las pruebas que extraen métodos del código pueden alterar la cifra.

El rendimiento se midió en el mismo equipo, sin red externa ni dibujo en el navegador.

**SonarQube** (primer análisis, 27/11/2026, 9,9 mil líneas de código, versión 1.0.0 del proyecto; el código de `addons` es el de `abf90ba`). Evidencia: [captura](linea_base/sonarqube_antes.png).

![Resumen de SonarQube antes de las mejoras](linea_base/sonarqube_antes.png)

El Quality Gate figura como **Passed**, pero no demuestra que se cumplan las metas del equipo: la cobertura es 7,1 % y hay incidencias de seguridad y fiabilidad con calificación C. La puerta predeterminada de SonarQube evalúa el código nuevo, que en un primer análisis no aporta comparación; confirmar sus condiciones en la pestaña *Quality gate*. El análisis reportó advertencias aún sin revisar.

**Datos actuales de la base** (todos los recorridos son simulados): 15 recorridos, 740 posiciones (736 simuladas), 34 incidencias, 12 métricas, 0 incidencias validadas y 0 métricas con exactitud de sincronización. Los promedios del dashboard (cumplimiento 50 %, puntualidad 68,75 %) **no son resultados operativos**.

**Interfaz:** capturas, 20 observaciones y 5 tareas de usabilidad en [LINEA_BASE_INTERFAZ.md](usabilidad/LINEA_BASE_INTERFAZ.md). Las pruebas con participantes están pendientes.

#### Clasificación de las 12 incidencias de seguridad (4 medias, 8 bajas)
Clasificación propuesta tras leer cada línea; el equipo debe aprobarla. Ninguna se ha cambiado todavía en SonarQube ni en el código.

| Cant. | Regla | Ubicación | Dictamen | Acción propuesta |
|--:|---|---|---|---|
| 4 | "password" detectado | `mobile_views.xml:44`, `fleet_rutas/.../res_config_settings_views.xml:105,107`, `fleet_traccar/.../res_config_settings_views.xml:30` | Falso positivo: es el atributo que enmascara el campo, no una credencial escrita | Marcar *False Positive* con esta justificación |
| 3 | HTTP inseguro | `fleet_traccar_sync.py:115`, `traccar_service.py:88`, `fleet_traccar/.../res_config_settings.py:10` | Riesgo aceptable solo para la red interna de Docker (`http://traccar:8082`) | Marcar *Accepted*; exigir HTTPS si Traccar está en otro equipo |
| 2 | Falta integridad de recurso externo | `static/mobile/index.html:11,13` | Válido: Leaflet se carga desde unpkg sin verificación | Añadir `integrity` y `crossorigin` |
| 3 | Uso de `pytz` | `fleet_metricas.py:301`, `fleet_posicion_gps.py:10`, `fleet_ruta.py:99` | Consistencia; Odoo 16 también usa `pytz` | Aceptar o migrar a `zoneinfo` con pruebas de horarios |

#### Clasificación de las 11 incidencias de fiabilidad (4 medias, 7 bajas)

| Cant. | Regla | Ubicación | Dictamen | Acción propuesta |
|--:|---|---|---|---|
| 3 | `aria-selected` en rol botón | `static/mobile/index.html:24` | Válida (accesibilidad) | `role="tablist"` en la barra y `role="tab"` en los botones |
| 3 | Uso de `pytz` | Las mismas tres de seguridad | Compartidas entre ambas categorías | La decisión de la tabla de seguridad |
| 1 | Igualdad con decimales | `fleet_algoritmos.py:109` | Menor: protege contra un segmento de longitud cero | Usar un umbral pequeño y probar el caso límite |
| 4 | `replaceAll` / `codePointAt` | `app.js:185-186`, `fleet_ui_fields.js:32` | Estilo; no se identificó un fallo | Corregir o aceptar con justificación |

Entre seguridad y fiabilidad hay **20 incidencias distintas**, porque 3 se cuentan en ambas.

**Límites del análisis:** no señaló H20 ni H21 (contraseña fija en Compose, que está fuera de `sonar.sources`, y CSRF desactivado). Cero *hotspots* no demuestra que el sistema sea seguro. Además, en la revisión manual, `mobile_views.xml:44` incluye la clave privada Web Push como campo invisible, por lo que se envía al navegador del administrador, en contra de lo que afirma `docs/APLICACION_MOVIL.md`; falta comprobarlo en ejecución.

---

## 3. A — Analizar

### 3.1 Catálogo de hallazgos
Severidad: Alta (5) compromete un requisito o la veracidad de resultados; Media (3) lo limita; Baja (1) es menor.

| ID | Categoría | Sev. | Hallazgo | Evidencia |
|---|---|---|---|---|
| H01 | Detección | Alta | Corredor, desviación y distancia estimada usan rectas entre paradas | `fleet_posicion_gps.py:152-155`, `fleet_metricas.py:192`, editor en `mapa.py` |
| H02 | Detección | Alta | Si el bus no llega, no hay incidencia de retraso u omisión hasta cerrar | `fleet_posicion_gps.py:258`, `fleet_ruta.py:516` |
| H03 | Detección | Alta | Inicio y cierre manuales; sin ellos no se evalúa el recorrido | `fleet_ruta.py:435-506`, `scheduled_actions.xml` |
| H04 | Detección | Media | Un solo punto fuera dispara desvío; solo una incidencia abierta por recorrido | `fleet_posicion_gps.py:160-212` |
| H05 | Detección | Baja | El exceso de velocidad nunca se genera; severidad fija en retraso y omisión | `fleet_incidencia.py:137` (sin llamadas) |
| H06 | Integración | Alta | `.env.example` no define `TRACCAR_WEBHOOK_SECRET`; sin él el webhook responde 401 y queda el sondeo de la última posición cada minuto | `.env.example`, `traccar_webhook.py:38-45` |
| H07 | Integridad | Alta | "Asignar ruta" cambia la ruta de un recorrido ya en curso | `mapa.py:480-494` |
| H08 | Integridad | Media | Editar una ruta borra sus paradas; la restricción lo impide si hay historial | `mapa.py:397`, `fleet_cumplimiento_parada.py:29` |
| H09 | Integración | Baja | `bus.bus.sendone` no existe en Odoo 16 y el error se silencia | `fleet_traccar_sync.py:147`, `traccar_webhook.py:205` |
| H10 | Métricas | Alta | Los promedios del dashboard mezclan recorridos simulados y reales | `fleet_dashboard.js:476-490` |
| H11 | Métricas | Alta | Método sin uso con valores fijos (88.6, 94.2, 98.1…) | `fleet_metricas.py:287-342` |
| H12 | Métricas | Media | Respuesta mide solo el cálculo; exactitud compara contra copia propia; detección sin falsos negativos | `fleet_metricas.py:241-271` |
| H13 | Datos | Alta | El XML de demo usa coordenadas de Quito y vehículos "online" ficticios (las rutas de la base actual sí están en Ambato) | `fleet_rutas_demo.xml`, `linea_base/datos_actuales.json` |
| H14 | Documentación | Alta | PDCA anterior con cifras no verificadas | `plan_pdca_mejora_continua.md` |
| H15 | Interfaz | Media | Indicadores repartidos en Panel, Métricas, Grafana y menú nativo; comparación por períodos limitada | `fleet_dashboard.js:6-14`, `menu_views.xml` |
| H16 | Interfaz | Media | Organización y colores observados por el ingeniero (O3) | Observación |
| H17 | Integración | Media | La web de Traccar no está integrada en Odoo | `fleet_dashboard.js` |
| H18 | Cliente | Alta | La app no calcula ETA ni próxima parada | `app.js`, `mobile.py:87-121` |
| H19 | Conectividad | Media | El túnel publica solo el receptor GPS; la PWA necesita Odoo por HTTPS | `docker-compose.tunnel.yml` |
| H20 | Seguridad | Media | Contraseña de administrador de Traccar fija en Compose y contraseña por defecto en Grafana | `docker-compose.yml:118,242` |
| H21 | Seguridad | Media | Rutas POST que escriben datos con CSRF desactivado | `mapa.py:79,352,458` |
| H22 | Evidencia | Alta | Sin los 10 recorridos ni GPS externo demostrado | Revisión 04/11 |
| H23 | Evidencia | Alta | SonarQube sin ejecutar y sin informe de cobertura | `sonar-project.properties` |
| H24 | Pruebas | Media | Sin pruebas Odoo completas ni de volumen; dependencias de prueba no instaladas localmente | `tests/` |
| H25 | Repositorio | Baja | Archivos temporales versionados | `tmp/pdfs/` |
| H26 | Integración | Alta | La instancia en ejecución no carga `fleet_rutas` ni `fleet_reports`; módulo instalado 16.0.1.0.0, código 16.0.2.0.0, `portal` sin instalar, contenedor `odoo:16` sin `pywebpush`; webhook responde 404 | Log de Odoo y consulta del 27/11 |
| H27 | Rendimiento | Media | Ingerir una posición pasa de 10 a 186 ms (p95) entre 100 y 10.000 posiciones del recorrido | `linea_base/resumen.md` |
| H28 | Detección | Baja | Omitir una parada intermedia genera además "incompleto" aunque se llegue al destino (según la definición de los escenarios) | E05, `fleet_ruta.py:523` |

### 3.2 Pareto de hallazgos
Frecuencia ponderada = suma de severidades. Son hallazgos de auditoría, **no fallos observados en operación**; los pesos son juicio del equipo.

| Categoría | Hallazgos | Puntos | % | % acumulado |
|---|---|---:|---:|---:|
| Integración, integridad, conectividad y rendimiento | H06–H09, H19, H26, H27 | 25 | 24,5 | 24,5 |
| Detección de incidencias | H01–H05, H28 | 20 | 19,6 | 44,1 |
| Evidencia, pruebas, documentación y repositorio | H14, H22–H25 | 19 | 18,6 | 62,7 |
| Métricas y datos | H10–H13 | 18 | 17,6 | 80,4 |
| Interfaz y cliente | H15–H18 | 14 | 13,7 | 94,1 |
| Seguridad | H20, H21 | 6 | 5,9 | 100 |
| **Total** | 28 | **102** | 100 | |

```mermaid
xychart-beta
    title "Pareto por categoría (puntos ponderados)"
    x-axis ["Integración", "Detección", "Evidencia", "Métricas", "Interfaz", "Seguridad"]
    y-axis "Puntos" 0 --> 26
    bar [25, 20, 19, 18, 14, 6]
```

**Lectura:** la distribución es pareja; no hay un 20 % de causas que explique el 80 %. Las cuatro primeras categorías suman 80,4 %.

**Errores de detección observados en los escenarios (simulados)**

| Causa | Escenario | Errores | % | % acumulado |
|---|---|--:|--:|--:|
| Corredor en línea recta (H01) | E02 | 1 | 20 | 20 |
| Sin persistencia del desvío (H04) | E08 | 1 | 20 | 40 |
| Una sola incidencia abierta (H04) | E07 | 1 | 20 | 60 |
| Definición de incompleto (H28) | E05 | 1 | 20 | 80 |
| Sin retraso en tiempo real (H02) | E11 | 1 | 20 | 100 |

Con 5 errores y un escenario diseñado para cada debilidad, la muestra **no permite un Pareto válido**; sirve como comparación antes/después. Repetirlo con los recorridos reales.

### 3.3 Ishikawa
**Efecto:** el sistema no evalúa de forma confiable ni automática el cumplimiento de rutas y horarios. Las ramas son causas encontradas en el código (con ID) o hipótesis por comprobar.

```mermaid
flowchart LR
    M["Método"] --> E
    Q["Máquina / infraestructura"] --> E
    D["Material / datos"] --> E
    ME["Medición"] --> E
    P["Personas"] --> E
    A["Entorno"] --> E
    E["Evaluación no confiable ni automática"]
    M1["Reglas evaluadas solo al llegar o cerrar - H02"] --> M
    M2["Inicio y cierre manual - H03"] --> M
    M3["Sin persistencia para desvíos - H04"] --> M
    Q1["Webhook sin secreto en la plantilla - H06"] --> Q
    Q2["Odoo sin HTTPS externo - H19"] --> Q
    D1["Trazado en línea recta - H01"] --> D
    D2["Demo en otra ciudad y simulados mezclados - H10 H13"] --> D
    ME1["Sin verdad de referencia ni falsos negativos - H12"] --> ME
    ME2["Sin recorridos ni SonarQube - H22 H23"] --> ME
    P1["Hipótesis: conductor olvida iniciar recorrido"] --> P
    P2["Hipótesis: ahorro de batería corta el GPS"] --> P
    A1["Hipótesis: zonas sin cobertura móvil"] --> A
    A2["Hipótesis: error GPS en calles estrechas"] --> A
```

### 3.4 Cinco porqués: falsos desvíos esperados
1. ¿Por qué se marcaría desvío en un recorrido normal? Porque el bus queda a más de 100 m del corredor.
2. ¿Por qué queda lejos si va por su vía? Porque el corredor es la recta entre paradas.
3. ¿Por qué es una recta? Porque la ruta solo almacena paradas, no su trazado.
4. ¿Por qué no hay trazado? Porque el modelo y el editor no lo incluyen.
5. **Causa raíz:** el requisito de "trazado o corredor geográfico de referencia" se implementó con la aproximación mínima y no se validó con recorridos reales.

### 3.5 AMFE (FMEA)
S, O, D de 1 a 10, estimados por el equipo; revisar tras las pruebas. NPR = S×O×D.

| Modo de fallo | Efecto | S | O | D | NPR | Acción |
|---|---|--:|--:|--:|--:|---|
| Webhook rechaza posiciones | Historial incompleto, falsas pérdidas de señal | 9 | 6 | 7 | 378 | Secreto obligatorio y prueba de salud |
| Desvío falso en curvas | Incidencias erróneas | 8 | 8 | 5 | 320 | Trazado vial y persistencia |
| Recorrido no iniciado | No hay evaluación | 9 | 5 | 6 | 270 | Inicio y cierre automáticos |
| Bus no llega y no hay alerta | Pasajero y administrador sin aviso | 8 | 5 | 6 | 240 | Cron de retraso |
| Simulados en indicadores | Resultados engañosos | 9 | 5 | 5 | 225 | Excluir por defecto |
| Ruta cambiada en curso | Historial inconsistente | 8 | 3 | 7 | 168 | Bloquear |
| ETA con GPS antiguo | Pasajero pierde el bus | 7 | 5 | 4 | 140 | No mostrar ETA si > 120 s |

---

## 4. I — Mejorar (ciclos PDCA)

### Ciclo 0 — realizado (04/11/2026)
- **Planificar:** reproducir ocho fallos de sincronización, cálculo y diagnóstico.
- **Hacer:** correcciones F01–F07 (`docs/2026-11-04/RESULTADOS_Y_CAMBIOS.md`).
- **Verificar:** antes 8 de 8 regresiones fallaban (`regresiones_antes.xml`); después 51 de 51 pruebas aprobadas (`pruebas_despues.xml`). Ejemplos: integridad GPS en el caso controlado pasó de 100 % a 10 %; retraso de 368 min erróneos a 8 min.
- **Actuar:** conservar las regresiones en la suite.

### Ciclo 0b — realizado (27/11/2026): despliegue de la versión actual
Hallazgos posteriores a la línea base; no modifican su Pareto.
- **Planificar:** resolver H26. Al construir la imagen, Odoo no arrancaba: `module 'lib' has no attribute 'GEN_EMAIL'`. Causa: `pywebpush` arrastraba `py-vapid 1.9.6`, que instalaba `cryptography 50.0.2`, incompatible con `pyOpenSSL 20.0.1` de la imagen. La prueba en copia usó la imagen sin esa dependencia y no lo detectó.
- **Hacer:** fijar `cryptography==3.3.2` en `config/Dockerfile.odoo` (pip elige `py-vapid 1.9.2`), añadir una importación de comprobación en la construcción, definir el secreto del webhook y actualizar módulos con respaldo previo.
- **Verificar:** antes, `base` y `web` no cargaban; después, inicio de sesión HTTP 200, `fleet_rutas` 16.0.2.0.0, webhook 401 sin token y 200 con token, manifiesto PWA 200, firma VAPID y cifrado push correctos, sin errores en el log tras 75 s. Se conservaron los conteos: 15 recorridos, 740 posiciones, 34 incidencias, 12 métricas.
- **Actuar:** probar siempre la imagen que se despliega. Pendiente: GPS real tras el cambio, envío push a un teléfono y revisar la antigüedad de `cryptography 3.3.2`.

### Ciclo 1a — realizado (27/11/2026): pérdida de posiciones del reenvío (H29)
H29 (Integración, severidad alta) se descubrió después de la línea base y no modifica su Pareto.
- **Síntoma:** con el teléfono de prueba, desde las 00:59 UTC del 28/11 Traccar tenía 50 posiciones y Odoo 4. Un compañero reportó un problema parecido en el despliegue en la nube (pendiente de confirmar que tenga la misma causa).
- **Planificar (causa):** una posición reenviada llegó con `id = 0`; Odoo la guardaba como identificador único y trataba las siguientes con 0 como duplicadas. Que todas las perdidas llegaran con 0 es una deducción, coherente con la reproducción.
- **Hacer:** el 0 se trata como "sin ID"; los duplicados sin ID se reconocen por vehículo, segundo y coordenadas (`buscar_equivalente`); cuando el cron o el historial traen el ID real se completa en el mismo registro; los conflictos de concurrencia ya no descartan la posición en el webhook.
- **Verificar:** misma prueba de integración en una copia de la base ([antes](ciclo_webhook/antes.json), [después](ciclo_webhook/despues.json)): antes 4 de 9 casos correctos y 0 de 10 posiciones reenviadas guardadas; después 9 de 9 y 10 de 10. Pytest: 64 aprobadas más 4 de `test_revision_pdf.py` ejecutadas sustituyendo `pytz`. Reproducir: `pwsh scripts/pruebas/prueba_posiciones.ps1`.
- **Primera comprobación real (teléfono en la red local, 28/11 03:58 UTC):** 2 de 2 posiciones distintas de Traccar aparecieron en Odoo, ambas por el reenvío (sin ID), unos 3 s después y sin errores. Muestra pequeña y sin recorrido en curso; no equivale a un recorrido documentado.
- **Actuar:** **pendiente** comparar Traccar y Odoo con un recorrido real posterior al cambio y probar en la nube. La concurrencia entre reenvío y cron no está cubierta por la prueba. Las posiciones perdidas pueden recuperarse con la sincronización de historial de cada recorrido.

### Ciclo 1 — Detección automática confiable (O2, O6)
| Fase | Contenido |
|---|---|
| P | Definir tolerancias y escenarios: puntual, atrasado, parada omitida, desvío, incompleto, sin señal. Medir línea base |
| D | Actualizar módulos e imagen (H26); secreto del webhook (H06); costo de ingestión (H27); regla de incompleto (H28); trazado vial por ruta y distancia geodésica (H01); desvío tras 3 posiciones seguidas o 60 s, un evento por episodio (H04); cron cada minuto para retraso y omisión (H02); inicio y cierre automáticos por horario y geocerca (H03); velocidad (H05); bloquear H07 y H08 |
| C | Precisión, exhaustividad, latencia y falsos desvíos frente a la línea base |
| A | Fijar umbrales en Ajustes; convertir cada fallo en prueba de regresión |

Tolerancias iniciales a justificar con datos: retraso 5 min (ejemplo del PDF); radio de parada 50 m; corredor 100 m; pérdida de señal 120 s.

### Ciclo 1b — realizado (28/11/2026): trazado vial y distancia geodésica (H01, O6)
- **Planificar:** evaluar desvíos y distancia contra el camino real y no contra rectas entre paradas.
- **Hacer:** un trazado por ruta con dos orígenes (OSRM o recorrido GPS), vista previa antes de guardar, pérdida de vigencia si cambian las paradas, rectas como respaldo; usado en desvíos, métricas, mapa del recorrido y app del pasajero; distancia recorrida geodésica WGS84; formularios con token CSRF y Leaflet con verificación de integridad en la página nueva.
- **Verificar:** 15 de 15 casos de integración ([resultados](ciclo_trazado/pruebas.json), `pwsh scripts/pruebas/prueba_trazado.ps1 -OsrmReal`) y 76 pruebas Pytest (sin `test_revision_pdf.py`). Los mismos 11 escenarios simulados, declarando en E02 su vía real ([después](ciclo_trazado/escenarios.json)):

| Métrica | Antes | Después |
|---|--:|--:|
| Precisión | 72,7 % | 80,0 % |
| Exhaustividad | 80,0 % | 80,0 % |
| Escenarios exactos | 6 de 11 | 7 de 11 |
| Desviación calculada en E02 (vía curva correcta) | 24,6 % | 0 % |

La mejora se debe a E02, diseñado para esta debilidad, y supone un trazado correcto; E05, E07, E08 y E11 siguen fallando.

- **OSRM real sobre las rutas de demostración (propuestas, no guardadas):**

| Ruta | Rectas (km) | OSRM (km) |
|---|--:|--:|
| Centro - UTA | 2,57 | 4,82 |
| Ficoa - UTA | 2,74 | 7,11 |
| Huachi - UTA | 2,38 | 3,36 |

OSRM calcula un camino para automóvil que puede incluir rodeos: **cada trazado debe revisarse**. No hay todavía una distancia medida en campo para calcular el error (meta ≤ 2 %).

![Vista de trazado](ciclo_trazado/vista_trazado.png)

- **Rendimiento:** calcular métricas de 1.000 posiciones contra 500 vértices tardó 567 ms (antes 49 ms con un trazado de 4 puntos). Los trazados de OSRM observados tienen 27 a 73 vértices; falta medir 10.000 posiciones.
- **Actuar:** **pendiente** definir los trazados reales, validar con recorridos distintos al de referencia y optimizar si el p95 supera 2 s.

### Ciclo 1c — realizado (28/11/2026): rodeos de OSRM en vías de doble calzada
- **Síntoma:** al probar una ruta real de 5 paradas, el trazado sobrepasaba el último punto y medía 42,0 km frente a 4,08 km en rectas.
- **Causa verificada:** las paradas estaban junto a la calzada de sentido contrario; OSRM avanzaba hasta un retorno en cada tramo.
- **Hacer:** buscar calzadas a 40 m o menos de cada parada y elegir la combinación de menor recorrido total (`nearest` y `table` de OSRM); aviso en la vista cuando el trazado supera el doble de las rectas.
- **Verificar:** la misma ruta pasó a 5,77 km (propuesta con el servicio real); 79 pruebas Pytest, 3 de ellas nuevas para la selección, y 15 de 15 casos de integración. En las rutas de demostración: Centro 4,82 → 3,72 km, Ficoa 7,11 → 6,91 km, Huachi 3,36 → 2,89 km.
- **Actuar:** revisar cada propuesta; el ajuste elige el camino más corto, que puede no ser el del bus. Los trazados guardados antes del cambio deben regenerarse. Las cifras OSRM del ciclo 1b son anteriores a esta corrección y `ciclo_trazado/pruebas.json` contiene las nuevas.

### Ciclo 1d — realizado (28/11/2026): trazado dentro de la creación de rutas
- **Planificar:** el usuario esperaba el trazado al marcar las paradas y encontraba los botones separados.
- **Hacer:** el editor ofrece **Guardar sin trazado** y **Continuar con trazado**; el segundo abre el paso 2 con la propuesta de OSRM calculada, sin guardarla, y opciones para volver o terminar. Al guardar paradas se conserva la distancia de un trazado aún vigente. Botones Trazado y Editar ruta juntos.
- **Verificar:** recorrido automatizado en una copia de la base (editor → paso 2 → guardar) sin errores de JavaScript ni de Odoo; 79 pruebas Pytest. Falta la prueba con usuarios.

| Paradas | Trazado |
|---|---|
| ![Editor](ciclo_trazado/06c_editor.png) | ![Paso de trazado](ciclo_trazado/06d_paso_trazado.png) |

### Ciclo 1e — realizado (28/11/2026): editar rutas con historial (H08)
- **Planificar:** editar una ruta con recorridos registrados fallaba (`ForeignKeyViolation`) porque el editor borraba todas las paradas.
- **Hacer:** conservar las paradas sin cambios; sustituir las modificadas archivando las que tengan historial; impedir cambios de paradas con un recorrido en curso; guardar ruta y paradas como una sola operación; proteger la edición y el borrado directos; mostrar cada recorrido con las paradas que registró. De paso, una tolerancia de 0 minutos ya no se convierte en 5.
- **Verificar:** la misma prueba en una copia de la base: [antes](ciclo_editar_ruta/antes.json) 1 comprobación correcta y varios grupos interrumpidos por error; [después](ciclo_editar_ruta/despues.json) 17 de 17. `pwsh scripts/pruebas/prueba_editar_ruta.ps1`.
- **Límite:** las paradas se conservan, pero el trazado de referencia no tiene versiones: reprocesar posiciones de un recorrido antiguo usa el trazado actual. Las métricas ya calculadas no cambian.

### Ciclo 1f — realizado (28/11/2026): reglas de desvío e incompleto (H04, H28)
- **Planificar:** corregir E05, E07 y E08: un punto aislado generaba desvío, solo se registraba un desvío por recorrido y omitir una parada intermedia marcaba "incompleto".
- **Hacer:** desvío confirmado con 3 lecturas seguidas fuera del corredor de 100 m, o 2 que abarquen 60 s; el episodio termina con 2 lecturas dentro; una incidencia por episodio, sin duplicarse al reprocesar; el cumplimiento y la marca "con desvío" usan episodios confirmados; "incompleto" solo sin llegada al destino; en rutas circulares el destino no cuenta al salir.
- **Justificación de tolerancias:** 3 lecturas descartan saltos aislados del GPS; el límite de 60 s cubre envíos poco frecuentes; 2 lecturas de retorno evitan dividir un desvío por oscilar en el borde. Son valores iniciales, **pendientes de ajustar con recorridos reales**. Consecuencia: un desvío más corto que ese mínimo no se registra.
- **Verificar:** 17 de 17 casos de integración ([resultados](ciclo_reglas/pruebas.json), `pwsh scripts/pruebas/prueba_reglas.ps1`) y 88 pruebas Pytest (sin `test_revision_pdf.py`). Mismos 11 escenarios simulados ([después](ciclo_reglas/escenarios.json)):

| Métrica | Línea base | Con trazado | Con reglas |
|---|--:|--:|--:|
| Precisión | 72,7 % | 80,0 % | 100 % |
| Exhaustividad | 80,0 % | 80,0 % | 90,0 % |
| Escenarios exactos | 6 de 11 | 7 de 11 | 10 de 11 |
| Eventos registrados en curso | 4 de 10 | 4 de 10 | 5 de 10 |

- **Lectura:** los escenarios se diseñaron para estas debilidades; el resultado muestra que se corrigieron, no la precisión en operación. Falla E11 (retraso sin llegada), que corresponde al siguiente bloque (H02).
- **Rendimiento:** con 10.000 posiciones, ingerir una tardó como máximo 202 ms dentro del corredor y 257 ms fuera (10 muestras; línea base p95 186 ms). H27 sigue pendiente.
- **Actuar:** las incidencias anteriores no se recalculan; validar con recorridos reales.

### Ciclo 1g — realizado (28/11/2026): incidencias en tiempo real y recorridos automáticos (H02, H03)
- **Planificar:** alertar sin esperar al cierre y no depender de iniciar y cerrar a mano.
- **Hacer:** tarea cada minuto, que además revisa la señal perdida de los recorridos reales en curso (antes solo cada 10 min):

| Regla | Condición |
|---|---|
| Inicio automático | Vehículo en el radio del origen entre 5 min antes y 60 min después de la hora programada |
| Sin iniciar | Pasada la tolerancia del origen (hasta 12 h) |
| Retraso en curso | Sin llegada y pasada la tolerancia de la parada |
| Omisión en curso | Se visitó una parada posterior; se resuelve si luego se visita |
| Cierre por llegada | Destino alcanzado y al menos la mitad de las intermedias |
| Cierre vencido | 60 min tras el fin previsto y 15 min sin posiciones |

  Una incidencia por recorrido, parada y tipo. Los recorridos **simulados** no se modifican. El inicio y cierre automáticos se desactivan con el parámetro `fleet_rutas.recorridos_automaticos = 0`.
- **Verificar:** 26 de 26 casos con hora controlada ([resultados](ciclo_automatico/pruebas.json), `pwsh scripts/pruebas/prueba_automatico.ps1`; en la primera ejecución falló 1 por una expectativa errónea de la prueba, que contaba un retraso legítimo de otra parada). Mismos 11 escenarios simulados ([después](ciclo_automatico/escenarios.json)):

| Métrica | Línea base | Con reglas | En tiempo real |
|---|--:|--:|--:|
| Precisión | 72,7 % | 100 % | 100 % |
| Exhaustividad | 80,0 % | 90,0 % | 100 % |
| Escenarios exactos | 6 de 11 | 10 de 11 | 11 de 11 |
| Eventos registrados en curso | 4 de 10 | 5 de 10 | 7 de 10 |

  Los 3 eventos restantes (E10) solo se conocen al cerrar el recorrido. En los escenarios la revisión se invoca al final de la traza: **no miden la latencia**, que en operación depende de la tarea de cada minuto.
- **Actuar:** pendiente validar con recorridos reales y ajustar los plazos.

### Ciclo 2 — Aplicación del pasajero con ETA (O1)
| Fase | Contenido |
|---|---|
| P | Criterio: MAE ≤ 3 min; sin ETA si la posición tiene más de 120 s |
| D | Proyectar el bus sobre el trazado; distancia restante a cada parada; velocidad reciente con respaldo de tiempos históricos; próxima parada, ETA y estado "a tiempo / atrasado"; publicar Odoo por HTTPS (H19) |
| C | Registrar ETA y llegada real en cada recorrido; probar en teléfono |
| A | Ajustar el modelo según el error por ruta y horario |

La app es una PWA servida por Odoo. Confirmar con el ingeniero que cumple "aplicación móvil sencilla aparte".

### Ciclo 2a — realizado (28/11/2026): estimación de llegada en la app del pasajero (O1, H18)
- **Hacer:** el vehículo se proyecta sobre el trazado; hasta la próxima parada se usa la velocidad de los últimos 3 min (o la prevista por el horario si está detenido) y después los intervalos del horario. No se muestra estimación con señal de más de 120 s, a más de 150 m del trazado o sin posiciones. La app presenta próxima parada, minutos, hora, puntualidad y la lista de paradas. No usa tiempos históricos.
- **Verificar:** 12 de 12 casos de integración ([resultados](ciclo_eta/pruebas.json), `pwsh scripts/pruebas/prueba_eta.ps1`) y 94 pruebas Pytest (sin `test_revision_pdf.py`). Error en 6 viajes **simulados** (ruta recta, velocidad constante por tramo, ruido de ±5 m, 414 estimaciones):

| Perfil | Error medio de la estimación (min) | Error de suponer el horario (min) |
|---|--:|--:|
| Puntual | 0,21 | 0,16 |
| Sale 6 min tarde | 1,06 | 5,88 |
| Lento | 1,39 | 5,78 |
| Rápido | 0,54 | 3,00 |
| Detenciones de 60 s | 0,49 | 1,00 |
| Congestión en un tramo | 1,28 | 3,55 |
| **Total** | **0,93** | **3,65** |

  Percentil 90 del error: 2,57 min. A 5 min o menos de la llegada: 0,47 min. Cálculo: 1,8 ms de media. Cumple la meta propuesta de 3 min **en simulación**; las calles, semáforos y paradas reales aumentarán el error.

![App con estimación (recorrido simulado)](ciclo_eta/app_estimacion.png)

  La captura usa un recorrido simulado en una copia, con posiciones fechadas hasta unos minutos después de la consulta.
- **Actuar:** medir con recorridos reales mediante `evaluar_estimaciones()`; valorar tiempos históricos por tramo; publicar Odoo por HTTPS (H19).

### Ciclo 3 — Experiencia en Odoo (O3, O4, O5)
| Fase | Contenido |
|---|---|
| P | Boceto, paleta y 5 tareas de usabilidad; medir antes |
| D | Un dashboard con mapa, 8 métricas de transporte, 4 de calidad, tendencias, comparación entre rutas y períodos y filtro real/simulado (H10, H15); eliminar H11; reorganizar menús (H16); pestaña Traccar (H17) |
| C | Repetir las tareas; contrastar cada indicador con una consulta SQL; capturas antes/después |
| A | Guía de estilo y pruebas visuales |

Integración de Traccar: probar primero un `iframe` autenticado. Puede bloquearse por cookies o por contenido mixto HTTP/HTTPS; en ese caso usar un proxy inverso en el mismo dominio. No incluir credenciales de administrador en la URL.

### Ciclo 3a — realizado (28/11/2026): Traccar dentro de Odoo (O5, H17)
- **Planificar:** consultar y administrar Traccar sin salir de Odoo y que sus dispositivos aparezcan solos. La creación automática de vehículos ya existía; ignoraba el nombre, reactivaba el seguimiento desactivado y no señalaba dispositivos ausentes.
- **Hacer:** pestaña **Traccar** en el dashboard (la web de Traccar embebida, con enlace a otra pestaña); parámetro opcional de URL para el navegador; nombre del dispositivo; respeto del seguimiento desactivado; estado "No disponible en Traccar"; los vehículos archivados no se duplican.
- **Verificar:** 16 de 16 casos de integración en una copia de la base con un Traccar simulado ([resultados](ciclo_traccar/pruebas.json), `pwsh scripts/pruebas/prueba_dispositivos.ps1`). La pantalla de acceso de Traccar se muestra dentro de Odoo:

![Pestaña Traccar](ciclo_traccar/pestana_traccar.png)

- **Actuar:** **pendiente** iniciar sesión dentro de la pestaña, crear un dispositivo real y verlo en Odoo, y probar el despliegue en la nube (con HTTPS hace falta una URL HTTPS de Traccar). La sesión de Traccar es independiente de la de Odoo.

### Ciclo 3b — realizado (28/11/2026): dashboard único y mapa en vivo (O4, H10, H15)
- **Planificar:** reunir en una pantalla lo que exigía recorrer varias pestañas, sin mezclar datos reales y simulados. Las métricas del desarrollo (pruebas, cobertura) quedan en SonarQube y este informe.
- **Hacer:** un Panel en Odoo con filtros de ruta, período y origen de datos; las 8 métricas de transporte con comparación frente al período anterior; mapa con ruta, rastro e incidencias; comparación entre rutas; evolución diaria; incidencias frecuentes y pendientes; últimos recorridos; las 4 métricas de calidad del sistema y la tabla de fórmulas. Se retiró la pestaña Métricas. Barras proporcionales, "Sin muestra" sin unidad y hora local en el mapa (U05, U08, U14).
- **Verificar:** 11 de 11 pruebas de los cálculos (`node scripts/pruebas/prueba_dashboard.mjs`), 94 pruebas Pytest (sin `test_revision_pdf.py`) y recorrido en una copia sin errores de JavaScript.

| Pantallas para consultar lo que pide la actividad 8 | Antes | Después |
|---|--:|--:|
| Pestañas necesarias | 5 | 1 (con desplazamiento) |

![Panel unificado, datos simulados](ciclo_dashboard/panel_despues.png)

- **Límites:** la selección por defecto muestra datos reales solo cuando existen recorridos reales medidos; hoy muestra simulados y lo indica. El mapa es en vivo y no responde a los filtros. La detección correcta se mide como precisión sobre incidencias validadas.
- **Actuar:** pendientes las pruebas de usabilidad con participantes y la comprobación de cada indicador contra una consulta SQL.

### Ciclo 3c — realizado (28/11/2026): navegación única y marca Traza bus (O3, H16)

**Planificar.** La aplicación tenía dos menús (barra superior y barra interna del dashboard) y dos secciones de recorridos. Se tomó como referencia la maqueta del equipo: cabecera de marca y menú lateral.

**Hacer.**
- Menú lateral propio que lee los menús de Odoo (respeta permisos), visible en panel, listas y formularios de Flota; en móvil se abre con un botón. Las demás aplicaciones no cambian.
- La barra superior queda como cabecera (aplicaciones, marca, avisos y usuario). Se eliminó la barra interna del dashboard.
- Entradas: Indicadores, Monitoreo GPS, Vehículos, Rutas y paradas, Asignaciones, Historial, Incidencias, Registros y Configuración (solo administradores).
- Paleta Traza bus (#0057FF, #6B6B6B, #385072, #EDF4FF, #FDFDFD) como valor por defecto y botón en Ajustes. Se añadieron dos colores configurables: menú lateral y texto secundario. Los mapas, el editor y el trazado usan el color principal elegido.

**Verificar.** En una copia temporal de la base: 25 capturas sin errores de interfaz (`usabilidad/navegacion_traza_bus/`) y 106 pruebas unitarias aprobadas. Las primeras ejecuciones detectaron y permitieron corregir: menú sobre el contenido, "Indicadores" abriendo la última pestaña usada y el grupo Configuración cerrándose solo.

**Actuar.** Instancia actualizada con respaldo previo. En otra instalación: actualizar el módulo y pulsar "Traza bus" en Ajustes si ya tenía colores guardados. Pendiente: historial unificado, estilo de monitoreo e indicadores y pantalla de asignación como en la maqueta; el editor y el trazado aún no muestran el menú lateral. Falta medir usabilidad con participantes.

### Ciclo 3d — realizado (28/11/2026): historial unificado (O3, U02)

**Planificar.** Para revisar un recorrido había que buscarlo en una tabla, elegir uno de tres iconos sin texto y cambiar entre cuatro pestañas; el mapa, las paradas y las incidencias no se veían juntos. Requisito de calidad (ISO/IEC 25010, usabilidad y mantenibilidad): responder "¿qué pasó en este recorrido?" en una sola pantalla.

**Hacer.**
- Una pantalla: filtros (fechas, ruta, vehículo, estado, datos reales o simulados), lista y detalle.
- Detalle: comparación programado/real/diferencia (inicio, llegada, duración, distancia), mapa o repetición, paradas con su estado, incidencias, registros GPS y ficha.
- Estados con texto además de color; lista y detalle navegables con teclado; en teléfono se muestra uno a la vez.
- Mapas: ruta programada discontinua sobre el recorrido real; repetición en hora local (antes UTC).
- Se corrigió una inyección de HTML: el nombre de la parada se mostraba sin escapar en el mapa del recorrido.
- Las reglas se separaron en `history_logic.js` y la pantalla en `trip_history.js`.

| Tarea T2 (ver paradas omitidas e incidencias de un recorrido) | Antes | Después |
|---|---|---|
| Clics desde el inicio | 3, más cambio de pestaña | 2 (Historial → recorrido) |
| Paradas e incidencias visibles a la vez | No | Sí (desplazando la página) |

Los clics se cuentan sobre la interfaz; el tiempo y los errores de personas aún no se han medido.

**Verificar.** `scripts/pruebas/prueba_historial.mjs` 16/16, cálculos del dashboard 11/11, 106 pruebas unitarias y capturas en una copia temporal sin errores (`usabilidad/historial_unificado/`). La revisión visual detectó y permitió corregir: botón "Volver" visible en escritorio, mapa sin encuadre en teléfono, tabla cortada, numeración de paradas distinta entre mapa y tabla y marcador final que tapaba la última parada.

**Actuar.** Instancia actualizada con respaldo. Pendiente: estilo de monitoreo e indicadores, pantalla de asignación y prueba de usabilidad con participantes.

### Ciclo 3e — realizado (28/11/2026): monitoreo e indicadores (O3, U02, U05, U06)

**Planificar.** El monitoreo repetía los vehículos en un panel y en una tabla, mostraba los botones de asignación en cada tarjeta y avisaba con ventanas emergentes. En el panel, el mapa ocupaba la primera pantalla y la comparación entre rutas era una tabla de diez columnas.

**Hacer.**
- Monitoreo en una pantalla: contadores que filtran (todos, en recorrido, con señal, sin señal), búsqueda, lista ordenada por urgencia, mapa y detalle del vehículo seleccionado con puntos de control (visitado, siguiente, sin visitar, pendiente) e incidencias.
- La asignación aparece solo en el detalle de un vehículo sin recorrido en curso; los mensajes se muestran en la página; se avisa si se pierde la conexión.
- La página del monitoreo pasó de texto dentro del controlador a `static/monitor/` (HTML, CSS, interfaz y reglas separadas); todo texto de usuarios se inserta como texto, no como HTML.
- Indicadores: tarjetas con icono y sentido de mejora, gráfico por ruta (colores validados para daltonismo, con valores y tabla alternativa), incidencias por tipo, calidad del software, seguimiento y el mapa en vivo al final. Una ruta sin mediciones se indica como tal, no como cero.

**Verificar.** Reglas del monitoreo 9/9, indicadores 12/12, historial 16/16, 106 pruebas unitarias y capturas en una copia temporal con un recorrido simulado en curso, sin errores (`usabilidad/monitoreo_indicadores/`). La revisión visual permitió corregir el encuadre cuando el vehículo está lejos de la ruta y la disposición de las tarjetas; el último ajuste de encuadre al seleccionar un vehículo no se volvió a capturar.

**Actuar.** Instancia actualizada con respaldo. Pendiente: pantalla de asignación y prueba de usabilidad con participantes.

### Ciclo 3f — realizado (28/11/2026): asignaciones validadas (O3, U12)

**Planificar.** Programar un recorrido exigía salir al formulario genérico; el sistema aceptaba dos recorridos del mismo vehículo o conductor a la misma hora y salidas pasadas, y "Asignar" en el monitoreo reemplazaba la ruta de la última salida programada del vehículo.

**Hacer.**
- Pantalla propia: lista de recorridos en curso, próximos y vencidos; formulario de ruta, vehículo, salida y conductor; llegada estimada y puntos de control con su hora prevista; guardar, iniciar, anular (con confirmación) y abrir ficha.
- Reglas en el servidor (`guardar_asignacion`): datos obligatorios, ruta activa con dos paradas o más, vehículo con GPS, salida no pasada, sin cruces de vehículo ni de conductor, solo se modifican programados. La pantalla avisa antes de guardar.
- El monitoreo usa las mismas reglas: reutiliza solo una salida de la misma ruta dentro de una hora; ya no sobrescribe otras.
- "Rutas y paradas" pierde la subpestaña Programación (duplicada) y gana "Programar recorrido".

| Tarea T4 (programar un recorrido) | Antes | Después |
|---|---|---|
| Camino desde el inicio | Rutas y programación → Programación → Ver registros → New | Asignaciones → Nueva asignación |
| Aviso de cruce de horario | No existía | Antes de guardar y en el servidor |

**Verificar.** Reglas de pantalla 13/13 (`prueba_asignaciones.mjs`), reglas del servidor en pytest (111 pruebas en total), integración sobre una copia de la base 14/14 (`ciclo_asignaciones/pruebas.json`) y flujo guardar, cruce, salida pasada, rechazo del servidor y anulación en la interfaz de una copia, sin errores (`usabilidad/asignaciones/`).

**Actuar.** Instancia actualizada con respaldo. Limitación: el formulario genérico ("Ver registros") no aplica estas reglas de cruce. Pendiente: prueba de usabilidad con participantes.

### Ciclo 3g — realizado (28/11/2026): paradas con posiciones espaciadas

**Hallazgo en prueba real.** Dos recorridos reales con el mismo dispositivo, ambos con datos móviles, sobre la versión `develop`. Datos exportados de Traccar y registros de Odoo.

| | Prueba A (16:39–16:47) | Prueba B (17:21–17:30) |
|---|---|---|
| Envíos recibidos por Traccar | 395 | 87 |
| Posiciones distintas | 384 | 11 |
| Intervalo entre posiciones (mediana) | 1 s | 50 s (máximo 88 s) |
| Distancia media entre posiciones | 7 m | 258 m |
| Precisión media del GPS | 3,4 m | 32 m |
| Paradas registradas | 7 de 7 | 4 de 7 |

**Analizar (causa raíz).**
- Origen: en la prueba B el teléfono dejó de generar posiciones seguidas, con peor precisión. La configuración de Traccar Client era correcta (precisión máxima, 1 m, 3 s). Se sospecha una restricción de ubicación o batería; **no está comprobado**.
- Defecto del sistema: una parada solo se marcaba si una posición caía dentro de su radio. Consecuencias observadas: omisiones falsas con sus avisos y recorrido sin cierre automático (2 de 5 intermedias).
- Defecto adicional (reproducido): una parada posterior junto a un tramo anterior se marcaba antes de tiempo.
- La misma lectura reenviada con otro ID se guardaba varias veces.

**Hacer.**
- Entre dos posiciones que siguen el trazado se marcan las paradas intermedias, con hora interpolada e identificada como **estimada**. No se rellena con huecos de más de 120 s, lecturas a más de 60 m de la ruta o avances no creíbles.
- Una lectura dentro de un radio solo cuenta si el vehículo va por esa parte de la ruta.
- La misma lectura (vehículo, segundo y lugar) se guarda una vez, aunque cambie su ID.
- El monitoreo avisa si, en marcha, llega una posición cada más de 20 s.

**Verificar.**

| Paso por 6 paradas a 28 km/h, radio 50 m (copia de la base) | Antes | Después |
|---|---|---|
| Envío cada 30 s | 4 de 6 | 6 de 6 |
| Envío cada 60 s | 3 de 6 | 6 de 6 |

- Integración 16/16 (`ciclo_paso/pruebas.json`), 119 pruebas unitarias y las suites anteriores aprobadas; los 11 escenarios no cambian de resultado.
- Repetición de la prueba B: 7 de 7 paradas. Es una **aproximación**: la ruta se reconstruyó con la traza de la prueba A y las paradas con sus llegadas, porque no se dispone de las coordenadas reales. Con la lógica anterior esa reconstrucción detecta 3 (en el servidor fueron 4).

**Actuar.** Instancia local actualizada; falta desplegar en el servidor de pruebas y repetir un recorrido real. Antes de cada prueba: comprobar en Traccar una posición nueva cada pocos segundos. Límites: la hora estimada supone velocidad constante en el tramo; sin trazado por calles las curvas quedan fuera del corredor y no se rellenan. Pendiente: estimación de llegada, avisos de la app y recálculo de métricas al validar incidencias.

### Ciclo 5a — realizado (28/11/2026): el estudiante elige sus rutas (O1)

**Planificar.** El administrador debía asignar a cada usuario sus rutas y el estudiante no podía consultar las demás. Referencia revisada: la aplicación móvil de la universidad (organizada por bus, nombres cortados, recorridos como párrafos largos, 86 avisos pendientes). En la prueba de la app propia: avisos de recorridos antiguos sin indicar la parada, botones de activar y desactivar a la vez y «0.0 km» en viajes en curso.

**Hacer.**
- El administrador crea cuentas y marca las rutas **visibles en la app**; cada usuario las **sigue** o deja de seguir.
- Cuatro secciones: Inicio (rutas seguidas y cuándo llega el bus), Explorar (buscar, en recorrido, cerca de mí), Avisos y Viajes.
- Detalle de ruta: mapa, estimación, salidas del día y paradas.
- Privacidad: no se envía ningún dato del conductor; posición solo de recorridos en curso; la ubicación del estudiante no sale del teléfono; historial de rutas seguidas y de 30 días.
- Avisos solo vigentes (recorrido en curso o últimas 24 h), con la parada.
- La lógica de la app pasó a un servicio sin acceso por RPC; el controlador comprueba el rol.
- Migración: las rutas con usuarios asignados quedan visibles.

**Verificar.** Integración de permisos 18/18 (`ciclo_app/pruebas.json`), reglas de la app 9/9, pruebas unitarias (124) y flujo en una copia sin errores: buscar, cerca de mí, seguir, rechazo sin CSRF y bloqueo del panel web (`usabilidad/app_fase1/`).

**Actuar.** Pendiente: parada propia y aviso de llegada (ciclo 5b) y prueba de usabilidad con estudiantes.

### Ciclo 5b — realizado (28/11/2026): mi parada, estimación y aviso de llegada (O1, H18)

**Planificar.** La app anunciaba la próxima parada del bus, no la del estudiante, y no avisaba de su llegada. La estimación aplicaba la velocidad solo a la próxima parada (entre las demás sumaba el horario) y con la señal atrasada mostraba «Está llegando · A tiempo».

**Hacer.**
- Cada usuario elige **su parada** por ruta; Inicio muestra cuándo llega a ella.
- Aviso «tu bus está por llegar» con 3, 5, 10 o 15 minutos de anticipación; uno por recorrido, parada y dispositivo; se descarta si la parada ya se visitó, la preferencia cambió o pasaron 10 minutos.
- El ritmo observado corrige también los tramos siguientes, con menos peso cuanto más lejanos (diferencias menores del 10 % se ignoran).
- Si según la última señal ya debería haber llegado, se indica que falta confirmación; se muestra la antigüedad de la señal.

**Verificar.**

| Error medio en paradas posteriores a la próxima (SIMULADO, copia de la base) | Antes | Después |
|---|--:|--:|
| Bus puntual | 0 s | 0 s |
| 25 % más lento | 80 s | 65 s |
| 60 % más lento | 188 s | 144 s |
| 25 % más rápido | 65 s | 59 s |
| Ritmo irregular | 35 s | 33 s |
| **Atasco en un solo tramo** | 52 s | **74 s** |
| **Total (402 estimaciones)** | 80 s | **70 s (−12 %)** |

La mejora no es uniforme: un atasco aislado se proyecta a los tramos siguientes y empeora. Se probaron otras ponderaciones; las que reducían más el total empeoraban más ese caso. El error de la próxima parada no cambia (0,93 min en `ciclo_eta`, 12/12). Integración de la app 31/31, reglas 10/10, unitarias 127 y flujo de elección de parada en una copia (`usabilidad/app_fase2/`). El envío real de la notificación al teléfono no se probó en este ciclo.

**Actuar.** Validar el error con recorridos reales y posiciones densas.

### Ciclo 5c — realizado (28/11/2026): rol de conductor en la app

**Planificar.** En la prueba real el teléfono envió una posición cada 50 s y nadie lo supo hasta revisar los registros. El conductor no tenía forma de ver su turno, iniciar o cerrar el recorrido ni avisar de un problema.

**Hacer.**
- Rol «Conductor (aplicación)», de tipo portal; Asignaciones permite elegirlo como conductor.
- **Mi turno:** recorridos del día, estado del GPS (bien, envía poco, sin señal) y siguiente parada con atraso o adelanto.
- Iniciar (desde 30 minutos antes hasta 120 después) con advertencia y confirmación si el GPS no envía bien; finalizar con confirmación.
- Novedades (tráfico, avería, desvío obligado u otra) que llegan como aviso a los seguidores; la misma no se repite en 5 minutos. No cuentan en la precisión de la detección automática.
- El conductor **no** registra dispositivos y solo ve y modifica sus recorridos. La app sigue sin enviar ubicación: lo hace Traccar Client.

**Verificar.** Integración 48/48 (incluye 17 casos del conductor: recorridos ajenos, horarios, GPS, novedades y permisos), 136 pruebas unitarias y flujo en una copia sin errores (`usabilidad/app_fase3/`). Un error al instalar el grupo nuevo (restricción evaluada antes de crearlo) se detectó en la copia y se corrigió antes de actualizar la instancia.

**Actuar.** Pendiente: prueba con un conductor real; revisar que el uso sea con el vehículo detenido.

### Ciclo 5d — realizado (28/11/2026): alta de cuentas y configuración del teléfono

**Planificar.** Crear cuentas una por una no escala y la configuración manual de Traccar Client se presta a errores; en la prueba fallida el envío fue deficiente sin que se supiera la causa.

**Hacer.**
- **Importar cuentas** desde CSV (nombre, correo, rol; hasta 500). Las existentes no se modifican; contraseñas temporales aleatorias descargables una vez; celdas protegidas contra fórmulas. Solo administrador del sistema.
- La app obliga a cambiar la contraseña temporal; hasta entonces su API está bloqueada.
- **Código QR por vehículo** con la dirección del receptor y los ajustes de envío. El formato se verificó en el código de Traccar Client (rama principal): URL http(s) del receptor con parámetros `id`, `accuracy`, `distance`, `interval`, `heartbeat`, `stop_detection`, `buffer`, `wakelock`. Se aplican sin confirmación, por lo que el código solo lo ve el administrador.

**Verificar.** Integración 62/62, 153 pruebas unitarias, flujo de cambio de contraseña, importación y QR en una copia (`usabilidad/app_fase4/`) y recorrido completo de la interfaz sin errores. La prueba en la interfaz detectó que un administrador sin permiso de contactos no podía importar (la integración usaba el usuario `admin`): corregido y cubierto con un caso. También se corrigió un botón «Ok» sobrante en las ventanas, causado por los estilos del tema.

**Actuar.** Escanear el QR con un teléfono real **no se ha probado**, ni que los ajustes (`stop_detection` desactivado) eviten los huecos observados. Probarlo antes de adoptarlos como procedimiento.

### Ciclo 5e — realizado (28/11/2026): menos pantallas y diagnóstico de la conexión GPS (O3, O5)

**Planificar.** «Rutas (tabla)» duplicaba «Rutas y paradas»; «Sincronización» y «Traccar» eran dos pantallas del mismo asunto y, en la prueba fallida, ninguna decía por qué vía llegaban las posiciones.

**Hacer.** «Rutas y paradas» incorpora búsqueda, visibilidad en la app, estado y acceso a la ficha, y la tabla sale del menú. Una sola entrada **Conexión GPS**: diagnóstico del reenvío, última posición por reenvío y por consulta, vehículos que requieren atención (sin señal, envío lento o ausentes en Traccar) y Traccar integrado. Cada posición registra su vía de recepción.

**Verificar.** 154 pruebas unitarias, 13/13 de recepción de posiciones (incluye la vía y el diagnóstico) y recorrido de la interfaz en una copia sin errores.

**Actuar.** Las posiciones anteriores no tienen vía registrada: el diagnóstico se basa en las nuevas.

### Ciclo 5f — realizado (28/11/2026): menú simplificado (O5)

**Planificar.** «Registros» repetía datos ya visibles en el Historial y el Monitoreo; las cuentas de la app ocupaban tres entradas; Grafana duplicaba la puerta de Indicadores; las notificaciones de la app estaban en los ajustes generales, Grafana en una pantalla sin menú y el catálogo de vehículos en dos entradas más.

**Hacer.** Los indicadores de cada recorrido pasan al Historial, con **Recalcular** tras validar incidencias. Una pantalla **Cuentas de la app** (crear, rol, contraseña, activar, importar CSV; solo administrador y solo cuentas de la app). **Ajustes** reúne Traccar, notificaciones, Grafana, colores y catálogo. Grafana se abre desde Indicadores. Configuración pasa de nueve entradas a tres: Conexión GPS, Cuentas de la app y Ajustes. Las tablas completas siguen disponibles con un botón en la pantalla correspondiente.

**Verificar.** 154 pruebas unitarias, 73/73 de la aplicación sobre una copia de la base, pruebas de lógica en Node y recorrido de la interfaz (56 capturas) sin errores.

**Actuar.** Falta comprobar con usuarios si localizan cada función sin ayuda (prueba de usabilidad pendiente).

### Ciclo 5g — realizado (29/11/2026): tableros de análisis integrados en Indicadores

**Planificar.** La rama `feature/mejoras_dashboard` aportaba cuatro tableros en un menú aparte de Indicadores, con un generador de datos sintéticos visible y lectura de todo el historial cada cinco segundos.

**Hacer.** Integración como secciones de **Indicadores**, sin menú duplicado; el generador queda solo como herramienta de pruebas; los datos de análisis se piden únicamente con un tablero abierto y cada minuto; comparaciones solo con rutas medidas y nombres sin recortes.

**Verificar.** 154 pruebas unitarias, pruebas de lógica en Node (incluidas las de análisis) y recorrido de la interfaz en una copia: las cuatro secciones, sus PDF, ampliación, filtros, registros, menú plegado y ancho de teléfono, sin errores.

**Actuar.** Los resultados disponibles proceden mayoritariamente de datos simulados: hacen falta recorridos reales para usarlos como evidencia.

### Ciclo 5h — realizado (29/11/2026): mapa, historial y justificaciones del conductor

**Planificar.** El conductor no veía el mapa ni sus recorridos anteriores y no podía explicar una incidencia.

**Hacer.** Panel de siguiente parada y mapa en **Mi turno**; sección **Historial** con trazado e incidencias; justificación con autor y fecha, visible para el administrador y sin alterar la validación ni los indicadores.

**Verificar.** Sobre copias temporales de la base: 87 de 87 casos de integración (14 nuevos de historial, permisos y justificación) y recorrido de la app en ancho de teléfono sin errores; 154 pruebas unitarias y pruebas de lógica en Node.

**Actuar.** Falta probarlo en un teléfono real durante un recorrido.

### Ciclo 5i — realizado (29/11/2026): horarios, seguimiento del conductor y estilo móvil

**Planificar.** Programar cada salida una por una era lento; en la app, los recorridos terminados se mezclaban con el actual y el bus se confundía con otros marcadores.

**Hacer.** Horario repetido con revisión previa y anulación por serie; app del conductor en **Mi turno**, **Seguimiento** e **Historial**; icono de bus en todos los mapas; bordes rectos.

**Verificar.** Pruebas de lógica y de integración (26 de 26 en programación, 87 de 87 en la app) y recorrido de la interfaz sobre una copia temporal.

**Actuar.** Falta validarlo con conductores y administradores reales.

### Ciclo 5j — realizado (29/11/2026): horario semanal, cruces e iconos

**Planificar.** El conductor no tenía una vista semanal; los cruces de horario no señalaban con claridad el recorrido que ocupaba y la ficha permitía crearlos.

**Hacer.** Pestaña **Horario** con PDF; control de cruces en el modelo y aviso detallado; selector **Una salida / Horario** dentro de la tarjeta; iconos en la app móvil.

**Verificar.** 154 pruebas unitarias, pruebas de lógica en Node, integración sobre copias temporales (app 91 de 91, programación 31 de 31 y las demás sin fallos) y recorrido de la interfaz sin errores.

**Actuar.** Falta validarlo con usuarios reales.

### Ciclo 5k — realizado (29/11/2026): endurecimiento del acceso

**Planificar.** La revisión mostró el gestor de bases accesible con la clave maestra por defecto, PostgreSQL publicado en todas las interfaces y registro público abierto.

**Hacer.** Gestor desactivado; base y paneles internos solo en la máquina; sin registro público ni recuperación por correo; longitud mínima de contraseña; sesiones inactivas de 3 días.

**Verificar.** Integración sobre copia temporal y comprobación de las respuestas y puertos de la instalación local.

**Actuar.** En el servidor: clave maestra propia, HTTPS y cambio de las contraseñas de administrador y de Traccar.

### Ciclo 5l — realizado (29/11/2026): datos de demostración e instalación limpia

**Planificar.** Faltaba una forma repetible de mostrar el sistema en un servidor nuevo.

**Hacer.** Generador de datos simulados con acciones crear, vivo, estado y borrar. Al probarlo apareció que la instalación en una base vacía fallaba por menús sin definición; se retiraron (misma corrección que en `develop`).

**Verificar.** En copia temporal: crear y borrar dejan los datos originales con los mismos conteos; en base vacía, instalación sin errores y datos creados.

**Actuar.** Retirar los datos de demostración antes de recoger evidencia real.

### Ciclo 4 — Evidencia y calidad (actividades 5 y 9)
| Fase | Contenido |
|---|---|
| P | Quality Gate: 0 bugs y vulnerabilidades críticas, cobertura ≥ 70 % en lógica propia, duplicación ≤ 3 % |
| D | SonarQube (H23); pruebas Odoo y de rendimiento (H24); credenciales y CSRF (H20, H21); demo en Ambato (H13); retirar cifras ficticias y temporales (H14, H25); 10 recorridos (H22) |
| C | Reporte antes/después, p50 y p95, matriz de casos |
| A | Ejecutar pruebas y análisis en cada integración |

Distribución sugerida de los 10 recorridos (entre 3 rutas):

| # | Ruta | Escenario | Resultado esperado | Obtenido | Origen (real/simulado) | Evidencia |
|--:|---|---|---|---|---|---|
| 1–3 | 1, 2, 3 | Puntual | Sin incidencias | | | |
| 4–5 | 1, 2 | Atrasado | Retraso | | | |
| 6 | 3 | Parada omitida | Omisión | | | |
| 7–8 | 1, 3 | Desvío | Desviación | | | |
| 9 | 2 | Pérdida de señal | Señal perdida | | | |
| 10 | 3 | Incompleto | Incompleto | | | |

---

### Evidencia de conectividad externa (28/11/2026) — R04 y R05
Prueba con un teléfono (Traccar Client), datos móviles y un túnel temporal de Cloudflare hacia el receptor GPS. Horas locales (UTC−5).

| Comprobación | Resultado |
|---|--:|
| Lecturas distintas en Traccar desde las 12:50 | 4 (en 6 registros) |
| Presentes en Odoo | 4 de 4 |
| Duplicadas o sobrantes en Odoo | 0 |
| Tiempo de Traccar a Odoo | mediana 3 s, máximo 30 s |
| Precisión GPS, mediana | 20 m |
| Peticiones al receptor desde el contenedor del túnel / desde la red local | 8 / 1 |
| Errores en Odoo | 0 |

| Wi-Fi apagado y datos móviles activos (12:59) | Traccar Client con la dirección del túnel (13:00) |
|---|---|
| ![Teléfono con datos móviles](conectividad/telefono_datos_moviles.png) | ![Traccar Client](conectividad/traccar_client_tunel.png) |

![Posiciones recibidas en Odoo](conectividad/odoo_posiciones.png)

La captura de Odoo muestra las lecturas de las 12:56:03, 12:56:24 y 12:56:51, que corresponden a tres de las cuatro comparadas; la cuarta (tomada a las 12:26:51 y recibida a las 12:53) no aparece en el recorte.

Las capturas del teléfono se tomaron pocos minutos después de los envíos (12:53 a 12:56), no durante ellos. Las posiciones no pertenecen a un recorrido.

### Ciclo 4a — realizado (28/11/2026): hallazgos pendientes de integridad, seguridad y datos

| Hallazgo | Corrección | Comprobación |
|---|---|---|
| H07 | Un recorrido iniciado no cambia de ruta ni de vehículo (modelo y botón del mapa) | El script de reproducción registra que está bloqueado; suites de edición, reglas y automático: 17, 17 y 26 casos correctos |
| H11 | Retirado el método sin uso con indicadores fijos | Sin referencias; 106 pruebas Pytest aprobadas (`pytz` sustituido) |
| H20 | La cuenta inicial de Traccar se toma de `.env`; ya no hay contraseña en Compose | Configuración Compose válida. La contraseña antigua sigue en el historial: **cambiarla** |
| H21 | Token CSRF en importar, crear y asignar ruta | En una copia: sin token se rechaza; el editor guarda con token |
| H13 | Datos de demostración en Ambato, marcados [DEMO] y sin estado GPS inventado | Revisión de sintaxis; no se reinstaló una base con demostración |
| H14 | Retirado el informe anterior con cifras sin evidencia | Queda un enlace a este informe |
| H25 | Retirados los temporales de `tmp/pdfs` | — |

## 5. C — Controlar

| Control | Frecuencia | Responsable | Reacción |
|---|---|---|---|
| Pytest y verificación de fuentes | Cada integración | Por asignar | No integrar si falla |
| Quality Gate SonarQube | Cada integración | Por asignar | Corregir antes de integrar |
| Estado del webhook y posiciones perdidas | Cada recorrido | Por asignar | Revisar secreto, túnel y teléfono |
| Gráfico p de recorridos con incidencia | Diario con datos | Por asignar | Investigar puntos fuera de límites (interpretar con al menos 20 muestras) |
| Error del ETA | Semanal | Por asignar | Recalibrar |
| Lista de verificación y DPMO | Fin de cada ciclo | Por asignar | Repriorizar |

## 6. Relación con ISO/IEC 25010

| Característica | Hallazgos | Evidencia a producir |
|---|---|---|
| Adecuación funcional | H01–H05, H18, H28 | Precisión, exhaustividad, MAE |
| Fiabilidad | H06–H09, H26 | Posiciones perdidas, recuperación |
| Eficiencia de desempeño | H12, H24, H27 | p50 y p95 por volumen |
| Capacidad de interacción | H15–H17 | Tareas de usabilidad |
| Seguridad | H20, H21 | SonarQube y pruebas de acceso |
| Mantenibilidad | H11, H23, H25 | Cobertura y duplicación |

## 7. Orden de trabajo
1. Línea base: hecha.
2. Reconstruir Odoo, actualizar módulos (con respaldo), configurar el secreto y recibir GPS con datos móviles (H26, H06).
3. Ciclo 1.
4. Ciclo 2.
5. Ciclo 3.
6. Ciclo 4: iniciar SonarQube antes de modificar código, para tener el "antes".
7. Recalcular sigma, completar comparaciones y preparar la defensa.
