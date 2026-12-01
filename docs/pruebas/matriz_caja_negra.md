# Matriz de pruebas de caja negra

Generada por `scripts/calidad/evidencias.py` a partir de `test_caja_negra.py`.

| ID | Requisito | Técnica | Entrada | Esperado | Resultado |
|---|---|---|---|---|---|
| CN-PUN-01 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 7, 54), 5)` | `'adelanto'` | Aprobado |
| CN-PUN-02 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 7, 55), 5)` | `'puntual'` | Aprobado |
| CN-PUN-03 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 8, 0), 5)` | `'puntual'` | Aprobado |
| CN-PUN-04 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 8, 5), 5)` | `'puntual'` | Aprobado |
| CN-PUN-05 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 8, 6), 5)` | `'retraso'` | Aprobado |
| CN-PUN-06 | RF Puntualidad | Valor límite | `(8.0, datetime.date(2026, 11, 29), fecha(2026, 11, 29, 10, 0), 5)` | `'retraso'` | Aprobado |
| CN-PAR-01 | RF Paradas | Partición válida | `(-1.25, -78.62, 50, [{'latitud': -1.25, 'longitud': -78.62, 'timestamp': fecha(2026, 11, 2…` | `True` | Aprobado |
| CN-PAR-02 | RF Paradas | Valor límite (~45 m) | `(-1.25, -78.62, 50, [{'latitud': -1.2504, 'longitud': -78.62, 'timestamp': fecha(2026, 11,…` | `True` | Aprobado |
| CN-PAR-03 | RF Paradas | Valor límite (~56 m) | `(-1.25, -78.62, 50, [{'latitud': -1.2505, 'longitud': -78.62, 'timestamp': fecha(2026, 11,…` | `False` | Aprobado |
| CN-PAR-04 | RF Paradas | Partición vacía | `(-1.25, -78.62, 50, [])` | `False` | Aprobado |
| CN-DES-01 | RF Desvíos | Partición válida | `(-1.25, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100)` | `False` | Aprobado |
| CN-DES-02 | RF Desvíos | Valor límite (~89 m) | `(-1.2508, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100)` | `False` | Aprobado |
| CN-DES-03 | RF Desvíos | Valor límite (~111 m) | `(-1.251, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100)` | `True` | Aprobado |
| CN-SEN-01 | RF Señal GPS | Valor límite | `([{'timestamp': fecha(2026, 11, 29, 8, 0)}, {'timestamp': fecha(2026, 11, 29, 8, 1, 59)}],…` | `0` | Aprobado |
| CN-SEN-02 | RF Señal GPS | Valor límite | `([{'timestamp': fecha(2026, 11, 29, 8, 0)}, {'timestamp': fecha(2026, 11, 29, 8, 2)}], 120…` | `0` | Aprobado |
| CN-SEN-03 | RF Señal GPS | Valor límite | `([{'timestamp': fecha(2026, 11, 29, 8, 0)}, {'timestamp': fecha(2026, 11, 29, 8, 2, 1)}], …` | `1` | Aprobado |
| CN-SEN-04 | RF Señal GPS | Valor límite | `([{'timestamp': fecha(2026, 11, 29, 8, 0)}, {'timestamp': fecha(2026, 11, 29, 8, 10)}], 12…` | `1` | Aprobado |
| CN-ASI-01 | RF Programación | Duración de la ruta | `(45, [0, 20])` | `45` | Aprobado |
| CN-ASI-02 | RF Programación | Manda el último punto | `(10, [0, 20])` | `20` | Aprobado |
| CN-ASI-03 | RF Programación | Sin datos | `(0, [])` | `30` | Aprobado |
| CN-ASI-04 | RF Cruces | Valor límite: se tocan | `(fecha(2026, 11, 29, 8, 0), fecha(2026, 11, 29, 8, 30), fecha(2026, 11, 29, 8, 30), fecha(…` | `False` | Aprobado |
| CN-ASI-05 | RF Cruces | Un minuto de cruce | `(fecha(2026, 11, 29, 8, 0), fecha(2026, 11, 29, 8, 31), fecha(2026, 11, 29, 8, 30), fecha(…` | `True` | Aprobado |
| CN-ASI-06 | RF Cruces | Contenido | `(fecha(2026, 11, 29, 8, 0), fecha(2026, 11, 29, 9, 0), fecha(2026, 11, 29, 8, 10), fecha(2…` | `True` | Aprobado |
| CN-ASI-07 | RF Programación | Valor límite | `(fecha(2026, 11, 29, 7, 55), fecha(2026, 11, 29, 8, 0))` | `False` | Aprobado |
| CN-ASI-08 | RF Programación | Valor límite | `(fecha(2026, 11, 29, 7, 54), fecha(2026, 11, 29, 8, 0))` | `True` | Aprobado |
| CN-CTA-01 | RF Cuentas | Partición válida | `(b'nombre,correo,rol\nAna,ana@uta.edu.ec,estudiante',)` | `''` | Aprobado |
| CN-CTA-02 | RF Cuentas | Rol omitido | `(b'nombre,correo,rol\nAna,ana@uta.edu.ec,',)` | `''` | Aprobado |
| CN-CTA-03 | RF Cuentas | Correo sin dominio | `(b'nombre,correo,rol\nAna,ana@uta,estudiante',)` | `'Correo no válido'` | Aprobado |
| CN-CTA-04 | RF Cuentas | Nombre vacío | `(b'nombre,correo,rol\n,ana@uta.edu.ec,estudiante',)` | `'Falta el nombre o es demasiado largo'` | Aprobado |
| CN-CTA-05 | RF Cuentas | Nombre de 121 letras | `(b'nombre,correo,rol\naaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa…` | `'Falta el nombre o es demasiado largo'` | Aprobado |
| CN-CTA-06 | RF Cuentas | Rol desconocido | `(b'nombre,correo,rol\nAna,ana@uta.edu.ec,jefe',)` | `'Rol no válido (estudiante o conductor)'` | Aprobado |
| CN-SEG-01 | RNF Seguridad | Inyección de fórmulas | `('=1+1',)` | `"'=1+1"` | Aprobado |
| CN-SEG-02 | RNF Seguridad | Inyección de fórmulas | `('@x',)` | `"'@x"` | Aprobado |
| CN-SEG-03 | RNF Seguridad | Inyección de fórmulas | `('Ana',)` | `'Ana'` | Aprobado |
| CN-SEG-04 | RNF Seguridad | Proveedor conocido | `('https://fcm.googleapis.com/fcm/send/abc',)` | `True` | Aprobado |
| CN-SEG-05 | RNF Seguridad | Sin cifrado | `('http://fcm.googleapis.com/x',)` | `False` | Aprobado |
| CN-SEG-06 | RNF Seguridad | Red interna | `('https://127.0.0.1/x',)` | `False` | Aprobado |
| CN-SEG-07 | RNF Seguridad | Dominio que imita | `('https://fcm.googleapis.com.mal.example/x',)` | `False` | Aprobado |
| CN-UNI-01 | RF Datos únicos | Placa con otro formato | `('PBA-1234', True)` | `'pba1234'` | Aprobado |
| CN-UNI-02 | RF Datos únicos | Espacios sobrantes | `('  Ruta   Sur ',)` | `'ruta sur'` | Aprobado |
| CN-UNI-03 | RF Datos únicos | Vacío | `(None,)` | `''` | Aprobado |
| CN-PUN-07 | RF Puntualidad | Fuera de rango | hora o tolerancia inválida | `ValueError` | Aprobado |
| CN-PUN-08 | RF Puntualidad | Fuera de rango | hora o tolerancia inválida | `ValueError` | Aprobado |
| CN-PUN-09 | RF Puntualidad | Fuera de rango | hora o tolerancia inválida | `ValueError` | Aprobado |
