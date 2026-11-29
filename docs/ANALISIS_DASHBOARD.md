# Dashboard de transporte y calidad · Traza bus

## Navegación y diseño

Los tableros están dentro de **Indicadores**, como secciones: **Resumen** (la vista anterior, con las fórmulas y el mapa), **Operación**, **Incidencias**, **Rutas y paradas** y **Calidad e integración**. No hay un segundo menú. La sección elegida se conserva al volver desde una tabla.

La paleta institucional de la rama usa azul `#0057ff`, hover `#0046cc`, selección `#edf4ff`, texto y lateral `#385072`, fondo `#fdfdfd` y tarjetas blancas. En esta instalación se aplicó esa paleta solicitada; su estado anterior quedó respaldado en `backups/dashboard_palette_before_20261128.json.backup`. Los colores siguen siendo configurables en Ajustes. Las series categóricas usan azul, verde, violeta, naranja, cian y gris; el semáforo expresa cumplimiento y conserva etiquetas, no depende solo del color.

La cabecera de cada tablero reúne las acciones y los filtros se despliegan con su botón. La cuadrícula ocupa el ancho disponible: dos gráficos por fila en escritorio y uno en pantallas pequeñas. Tarjetas numéricas: cuatro, dos o una según el ancho. Los SVG conservan proporción; leyendas y controles pueden ocupar varias líneas sin desplazar horizontalmente la página.

El botón de menú de la cabecera alterna una barra de 250 px y una columna de iconos de 72 px. La elección de escritorio se conserva en `localStorage.traza_menu`. Al pulsar un grupo en modo compacto se expande para mostrar sus hijos. En móvil se usa un panel superpuesto, con fondo atenuado, cierre al seleccionar, al pulsar fuera o con Escape, y foco de teclado limitado al menú abierto. La barra se fija desde el borde inferior real de la cabecera hasta el borde inferior de la ventana, independientemente de la altura o scroll del contenido; sus opciones pueden desplazarse verticalmente. Respeta la preferencia de movimiento reducido.

Cada gráfico tiene un pequeño icono **Ampliar** que abre un modal sobre el tablero, con fondo atenuado, márgenes visibles y scroll propio, también en móvil. Se cierra con la X, Escape o pulsando el fondo exterior, y el foco vuelve al botón de origen. El gráfico conserva sus filtros, leyendas, unidades e interactividad. Al seleccionar una barra, punto o celda se aplica el filtro y se cierra el modal para mostrar el tablero filtrado. La ampliación utiliza el servicio de diálogos de Odoo y no activa la pantalla completa del navegador.

## Fuentes y reglas de cálculo

| Fuente Odoo | Uso |
|---|---|
| `fleet.ruta`, `fleet.vehicle` | Catálogos dinámicos, nombres y filtros. |
| `fleet.recorrido` | Fecha programada, vehículo, ruta, estado, origen simulado, ejecución y comparación histórica de duración. |
| `fleet.metricas.recorrido` | Ocho indicadores de transporte y cuatro de calidad persistidos. |
| `fleet.incidencia` | Tipo, severidad, detección, resolución actual y validación humana. |
| `fleet.cumplimiento.parada` | Visitas, retrasos y omisiones registradas. |
| `fleet.posicion.gps`, mediante `read_group` | Cantidad de posiciones y originales por recorrido; no se descargan payloads. |
| `fleet.traccar.sync` | Historial global de intentos, duración, posiciones nuevas, duplicados y errores. |

La lectura ORM respeta permisos y pagina las listas. Los datos de los tableros solo se piden cuando uno está a la vista y se renuevan cada minuto (o con **Actualizar**). Las rutas y datos nuevos se incorporan automáticamente. Se conserva la última lectura si falla una actualización. No se modifican fórmulas, modelos ni algoritmos de detección.

Los porcentajes y tiempos de tarjetas son medias aritméticas por recorrido medido, sin ponderar por cantidad de paradas o posiciones. **Sin muestra** significa ausencia de mediciones elegibles, no cero. La exactitud y precisión persistidas solo se muestran cuando sus banderas de disponibilidad están activadas. Se contrasta esa disponibilidad con los originales y validaciones actuales, que pueden discrepar.

## Filtros e interactividad

Ruta, vehículo, origen real/simulado, período móvil 7/30/90 días o calendario año/mes/día seleccionan una cohorte de recorridos. Elegir calendario limpia el período móvil; elegir período limpia el calendario. Las opciones se obtienen de los datos. Las series pueden agruparse por día, mes o año. La selección inicial usa 30 días y origen automático: real si existen reales medidos; en caso contrario simulado. La mezcla debe elegirse explícitamente.

Pulsar una barra por ruta, un punto temporal, una burbuja o una categoría de estado filtra los gráficos y KPIs de la cohorte. El contexto visible identifica la selección y permite quitarla. Las barras tienen un área completa de selección y soporte Enter/Espacio. La matriz vehículo/ruta permite seleccionar ambos filtros desde una celda; su etiqueta de fila selecciona solo vehículo. Los controles y filtros se conservan en `sessionStorage.fleet_dashboard_analysis`; Atrás recupera la pestaña y filtros al volver de registros.

**Ámbito global:** sincronizaciones solo responden a la fecha. Sus gráficos lo declaran: no existe una relación fiable con ruta, vehículo u origen del recorrido. No se simula interactividad entre dominios que carecen de esa relación. La resolución de incidencias se agrupa por detección, no por fecha de cierre, que el modelo no guarda.

## Indicadores, metas y tendencia

| Indicador | Unidad | Meta inicial editable | Dirección |
|---|---|---|---|
| Cumplimiento de ruta | % | 95 | Mayor |
| Puntualidad | % | 95 | Mayor |
| Retraso promedio | min | 5 | Menor |
| Paradas cumplidas | % | 98 | Mayor |
| Integridad GPS | % | 98 | Mayor |
| Exactitud Traccar–Odoo | % | 99 | Mayor |
| Tiempo de cálculo | ms | 250 | Menor |
| Precisión de incidencias | % | 95 | Mayor |

Son metas de referencia del tablero, no umbrales oficiales ISO. El filtro por meta evalúa cada recorrido antes de agregar. La tarjeta evalúa la media seleccionada. Para porcentajes de dirección mayor, riesgo llega hasta cinco puntos bajo la meta; para dirección menor, hasta un 25 % sobre ella (mínimo un punto si la meta es cero). El resto queda fuera. Ausencia de muestra se identifica por separado.

La flecha compara los dos últimos períodos consecutivos disponibles de la agrupación elegida e identifica ambos. Subir no siempre es bueno: depende de la dirección. Sin períodos consecutivos no se inventa comparación. El minigráfico usa la misma serie. El velocímetro está en **Filtros → Metas de referencia**.

## Gráficos y preguntas que responden

### Operación · cuatro gráficos

| Gráfico | Pregunta |
|---|---|
| Puntualidad y cumplimiento en el tiempo | ¿Mejoran ambos indicadores o se deteriora alguno? |
| Anillo de recorridos por estado | ¿Qué proporción terminó, tuvo incidencias o sigue programada? |
| Duración real frente a programada por ruta | ¿Qué horarios se alejan de la ejecución observada? |
| Histograma del retraso | ¿El promedio esconde viajes con retrasos muy altos? |

La comparación de duración usa fechas programadas del propio recorrido, no la duración actual de una ruta editada. El histograma usa una observación por recorrido y conserva la cola ≥20 min. Mediana, P90/P95 emplean interpolación lineal de la muestra ordenada; la desviación es poblacional.

### Incidencias · tres gráficos

| Gráfico | Pregunta |
|---|---|
| Barras apiladas por tipo y severidad | ¿Qué problemas predominan y cuántos son críticos? |
| Estado actual por fecha de detección | ¿Qué eventos de cada período siguen pendientes hoy? |
| Antigüedad de pendientes prioritarios | ¿Qué problemas graves llevan más tiempo sin resolver? |

Los KPIs muestran total, críticas pendientes, porcentaje resuelto y confirmación humana. El gráfico de pendientes conserva hasta ocho registros ordenados por severidad y antigüedad; no afirma ser tiempo de resolución. Resolver no equivale a confirmar verdadero/falso positivo.

### Rutas y paradas · cinco gráficos

| Gráfico | Pregunta |
|---|---|
| Barras de paradas con mayor retraso | ¿Dónde se concentra la demora de las visitas? |
| Mapa de calor vehículo/ruta | ¿Qué combinaciones alcanzan la meta de puntualidad? |
| Puntualidad y cumplimiento agrupados por ruta | ¿Qué ruta cumple mejor y en qué indicador? |
| Duración real menos programada | ¿Qué rutas necesitan revisar su tiempo previsto? |
| Dispersión duración/retraso | ¿Los viajes más largos también son los más retrasados? |

Solo se usan evaluaciones de viajes completados o con incidencias. Una evaluación ausente no es una omisión. Las paradas futuras de un viaje en curso no se cuentan como incumplidas. Retraso de visitas = media de `max(0, retraso_min)` de visitas cumplidas; los adelantos no compensan demoras. La diferencia de duración admite valores positivos y negativos. La dispersión usa cada recorrido medido.

### Calidad e integración · nueve gráficos

| Gráfico | Pregunta |
|---|---|
| Matriz de metas por ruta | ¿Qué ruta y dimensión quedan por debajo del objetivo? |
| Integridad/exactitud en el tiempo | ¿Cae la calidad de los datos con el tiempo? |
| Integridad, exactitud y precisión agrupadas | ¿En qué dimensión presenta brechas cada ruta? |
| Dispersión tiempo de cálculo/integridad | ¿Un cálculo más lento coincide con peor integridad? |
| Validación de incidencias por ruta | ¿Hay evidencia humana o solo indicadores guardados? |
| Posiciones nuevas/errores diarios | ¿Hay carga recibida o errores de registros? |
| Anillo de estado de los intentos | ¿Qué proporción de intentos terminó correctamente? |
| Duración media de sincronización por día | ¿Cuándo se vuelve lenta la integración? |
| Errores de registros por día | ¿En qué fechas se concentran fallos de recepción? |

Éxito de intentos = completados / (completados + fallidos). No es uptime. Duración media usa intentos finalizados con fecha de fin. Duplicados evitados suma el contador persistido, no identifica posiciones únicas entre todos los intentos. El tiempo de cálculo guardado excluye red y renderizado. Incidencias de transporte y errores de recepción no son defectos únicos del software. No hay fuentes vivas para pruebas ejecutadas, satisfacción ni disponibilidad temporal: no se inventan esos indicadores.

## Volumen, muestreo y exportación PDF

Las agregaciones se reutilizan mientras no cambian datos ni filtros. Para evitar gráficos ilegibles, la vista normal limita barras/matrices a 12 filas y columnas a 24 grupos; al ampliar permite hasta 40 filas y 80 grupos. Matrices de más de ocho columnas avisan del recorte y ofrecen el filtro de ruta para explorar las restantes. Las series largas y nubes muestran hasta 240 puntos temporales y 600 burbujas, respectivamente, mediante selección determinista de observaciones; no se presentan como una agregación estadística. La nota indica el tamaño de la vista cuando hay recorte. **Los KPIs y estadísticas siempre usan la cohorte completa.**

El PDF descarga la pestaña actual en una página vertical del tamaño del tablero, con cuatro KPIs, tendencias/metas cuando corresponden, resumen, pestañas, cuadrícula de dos columnas, títulos, leyendas, unidades y filtros. Conserva la vista y el muestreo de pantalla; no pretende exportar todos los registros ni incluir el velocímetro oculto dentro de filtros. Es vectorial, puede ampliarse y no necesita una impresora virtual. Una actualización posterior no altera la instantánea descargada.

La ruta `/fleet_rutas/analisis/pdf` exige sesión, permiso de lectura de métricas y CSRF. Limita y valida la entrada. No guarda adjuntos. La instantánea procede del navegador y no es un certificado de auditoría de la base.

## Generador para pruebas de carga

La aplicación no genera ni muestra datos sintéticos. Para probar el rendimiento de los cálculos hay un generador solo de consola, que escribe un JSON y no toca Odoo:

```powershell
node scripts/generar_datos_dashboard.mjs --count=10000 --routes=20 --days=365 --seed=741 --output=tmp/dashboard-prueba.json
```

Está en `scripts/pruebas/datos_dashboard.mjs` y lo usa `prueba_analisis.mjs`. Las comparaciones por ruta incluyen solo las rutas con mediciones en la selección.

## Archivos y validación

- `fleet_dashboard.js`: secciones de Indicadores y lectura de los datos de análisis.
- `fleet_sidebar.js`: barra lateral plegable.
- `fleet_analytics.js`, `quality_charts.js`: interfaz, filtros, ampliación y gráficos.
- `analytics_data.js`, `transport_data.js`, `quality_data.js`: cohortes y descripción de gráficos.
- `fleet_analytics.css`: estilos aislados bajo `.analytics_bi`.
- `controllers/analytics_pdf.py`, `quality_pdf.py`: PDF vectorial.

Pruebas: `node scripts/pruebas/prueba_analisis.mjs` y, sobre una copia temporal de la base, `.\scripts\usabilidad\capturar.ps1` (secciones, PDF, ampliación, filtros, registros y teléfono).

## Evidencia y límites de calidad de la muestra operativa

### Auditoría de la muestra disponible (28/11/2026)

Consulta directa a PostgreSQL y revisión de los modelos/generador:

- **60 métricas**, todas asociadas a recorridos simulados. Las 60 tienen `calidad_sync_disponible` y `deteccion_validada` activados.
- **1.497 posiciones GPS**, ninguna con `payload_origen`. Todas están asociadas a recorridos; sus fechas abarcan del 04 al 10 de noviembre de 2026.
- **52 incidencias**: 2 pendientes y 50 con validación vacía. **Cero verdaderos positivos y cero falsos positivos confirmados**.
- Los 60 registros de métricas tienen `n_gaps_senal` y `duracion_gaps_seg` en NULL. No se representan como cero pérdidas.
- La consulta inicial de sincronizaciones encontró **711 completadas y 16 fallidas**, entre el 10 y el 28 de noviembre. Estos conteos continúan cambiando con el cron. La proporción de intentos completados sería aproximadamente 97,8 %, pero no es disponibilidad temporal del sistema.

El script `scripts/generar_datos_completos.py` inserta métricas de calidad con valores aleatorios de demostración y activa ambas banderas de disponibilidad. Esto explica que existan porcentajes guardados sin los originales o validaciones correspondientes. La interfaz conserva los KPIs solicitados y los identifica como simulados, pero ahora contrasta las banderas con la evidencia actual y muestra la discrepancia.

Hay además un pendiente en el cálculo existente: `validacion != 'pendiente'` puede incluir registros con validación vacía, por lo que esa condición no prueba confirmación humana. Los nuevos gráficos consideran revisados exclusivamente `verdadero` y `falso`. Esta tarea no modifica las fórmulas persistidas ni rellena validaciones o payloads históricos.

