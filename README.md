# Asistente de preselección para el estudio ficticio EST-01

> **Aviso.** EST-01 **no es un protocolo real**, las notas del paquete `problema-3` son **100 % ficticias** y sus datos personales son inventados. Esto es un prototipo de apoyo a la decisión, **no un dispositivo médico**: el asistente nunca contacta al paciente ni decide la inclusión. Decide siempre una persona (médico tratante y equipo científico).

## Qué hace

Lee la nota clínica de un paciente, la compara con los criterios de EST-01 y, si la persona podría ser candidata (o faltan datos para saberlo), prepara un aviso breve para el médico tratante. Para **cada criterio** responde `cumple`, `no cumple` o `sin información` y cita la frase **literal** de la nota.

| | Criterio EST-01 |
|---|---|
| I1 | Edad de 40 a 75 años |
| I2 | Diabetes tipo 2 (CIE-10 **E11**) diagnosticada hace 1 año o más |
| I3 | HbA1c entre 7,5 % y 10 % |
| E1 | Exclusión: embarazo (**no aplica** si la persona es hombre o tiene más de 50 años) |
| E2 | Exclusión: insuficiencia renal grave (VFG < 30 mL/min) |
| E3 | Exclusión: uso de insulina |
| E4 | Exclusión: participación en otro estudio en los últimos 6 meses |

Fecha de referencia para «hace 1 año» y «últimos 6 meses»: **16-12-2026** (`REF` en `extractor.py`). Estados por criterio: `cumple`, `no cumple`, `sin información` y, solo en embarazo, `no aplica`.

Resultado por paciente (R4): **posible candidato** (todas las inclusiones y ninguna exclusión), **no candidato** (incumple una inclusión o cumple una exclusión) o **revisar** (falta información). Ante la duda siempre **revisar** (R5).

## Cómo ejecutarlo

```bash
python evaluar.py                                  # lee datos/problema-3, escribe resultados/ y esta sección del README
python -m unittest discover -s tests -t . -v       # criterios de aceptación CA1-CA7
```
Solo usa la biblioteca estándar de Python 3.9+. Sin red, sin claves, sin costo. Los datos del desafío están en `datos/problema-3/` (copiados sin cambios).

## Arquitectura

```
nota original ──► redactar (R6) ──► PuertaExterna ──► extractor ──► verificar citas (R3) ──► decidir (R4/R5)
 (con PII)        [NOMBRE] [RUT]    bloquea si queda   reglas por      cita ∉ nota ⇒ «sin         posible / no /
                  [TELEFONO]...     PII y registra     criterio        información»                revisar
                                    lo enviado                                                        │
                                                                    aviso ≤ 60 palabras (PAC-###) ◄───┘
                                                                    informe con citas · registro visto/aceptó/descartó
```

| Módulo | Regla |
|---|---|
| `elegibilidad/privacidad.py` | R6: redacción de nombres, teléfonos, correos y RUT; detector de fugas que falla cerrado |
| `elegibilidad/extractor.py` | R1, R2: un extractor por criterio, con negaciones, familiares, hipótesis y datos históricos; CIE-10 |
| `elegibilidad/evaluador.py` | R3, R4, R5: verificación literal de citas, decisión, `PuertaExterna` |
| `elegibilidad/aviso.py` | R7: aviso, informe con evidencia, bitácora de respuesta del médico (sin función de contacto al paciente) |
| `elegibilidad/linea_base.py`, `evaluar.py` | R8: reglas simples de palabras clave y métricas |

### Decisiones de diseño que conviene conocer

- **El «modelo» es local y por reglas.** Cumple «sin servicios pagados». Para usar un LLM se reemplaza `extraer` por una función con la misma salida y se pasa a `PuertaExterna(modelo=...)`: solo recibirá texto redactado, y sus citas pasan por la misma verificación literal (una cita inventada invalida el criterio y manda al paciente a «revisar»).
- **Cita por criterio.** Para «no cumple» por negación la cita incluye la negación («No usa insulina»), no solo la palabra clave.
- **El aviso no lleva citas** (60 palabras no alcanzan); remite al informe del paciente, que sí las muestra todas.
- **Casos donde el asistente prefiere «sin información»:** HbA1c en otra unidad, diagnóstico dado solo como año del año pasado, «insuficiencia renal» sin grado, insulina solo como posibilidad futura («se plantea iniciar»), insulina de un familiar, evidencia contradictoria.
- **Lista de medicación.** «Tratamiento actual: …» sin insulina se acepta como evidencia de «no usa insulina». Es una decisión de riesgo documentada; si el equipo la considera insegura, se elimina en `_insulina`.

## Resultados

<!--METRICAS-->
### Conjunto oficial: 30 notas etiquetadas (10 candidatos, 14 no candidatos, 6 por revisar)

| Método | macro-F1 | Exactitud | Recall «posible candidato» | Candidatos perdidos (→ «no candidato») | Falsos «posible candidato» |
|---|---|---|---|---|---|
| **Asistente (reglas + verificación de citas)** | 1.00 | 1.00 | 1.00 | 0 | 0 |
| Regla simple de palabras clave (con negación básica) | 0.55 | 0.63 | 0.90 | 1 | 9 |
| Regla simple de palabras clave (ingenua) | 0.21 | 0.47 | 0.00 | 10 | 0 |

- Citas literales verificadas: **204/204**. Costo por nota: **US$ 0,00** (modelo local, sin servicios pagados); 1.0 ms por nota.
- Las 60 notas del paquete: decisiones {'posible candidato': 20, 'no candidato': 28, 'revisar': 12}; **32 avisos** (posible candidato o revisar) registrados en `resultados/bitacora_avisos.jsonl`; **0 datos personales** filtrados a salidas o envíos; **0 citas no literales**.
- Que el asistente acierte las 30 notas **no demuestra que sea bueno**: desarrollé las reglas viendo estas notas (ver «Limitaciones»). Las otras 30 notas no tienen etiqueta, así que no se pueden medir.

### Casos difíciles propios: 12 notas que escribí (abreviaturas, negaciones, ambigüedad, familiares, unidades)

| Método | macro-F1 | Exactitud | Recall «posible candidato» | Candidatos perdidos (→ «no candidato») | Falsos «posible candidato» |
|---|---|---|---|---|---|
| **Asistente (reglas + verificación de citas)** | 0.76 | 0.75 | 0.60 | 0 | 1 |
| Regla simple de palabras clave (con negación básica) | 0.22 | 0.25 | 0.40 | 1 | 3 |
| Regla simple de palabras clave (ingenua) | 0.13 | 0.25 | 0.00 | 5 | 0 |

### Análisis de errores por criterio (30 oficiales + 12 propias)

| Criterio | Aciertos |
|---|---|
| I1 Edad 40 a 75 años | 42/42 |
| I2 Diabetes tipo 2 diagnosticada hace >= 1 año | 42/42 |
| I3 HbA1c entre 7,5 % y 10 % | 40/42 |
| E1 Embarazo (exclusión) | 42/42 |
| E2 Insuficiencia renal grave (exclusión) | 42/42 |
| E3 Uso de insulina (exclusión) | 42/42 |
| E4 Otro estudio en los últimos 6 meses (exclusión) | 41/42 |

### Tres errores explicados

| # | Caso | Criterio | Esperado | Obtuvo | Decisión esperada → obtenida |
|---|---|---|---|---|---|
| 1 | DIF-02 | E4 | no cumple | sin información | posible candidato → revisar |
| 2 | DIF-03 | I3 | cumple | sin información | posible candidato → revisar |
| 3 | DIF-04 | I3 | no cumple | cumple | no candidato → posible candidato |

1. **DIF-02 / E4** — La nota dice «Sin estudios». El sistema solo reconoce «estudio» junto a términos clínicos (ensayo, estudio clínico, otros estudios, participación en estudios) porque «estudios» también puede ser nivel educacional o exámenes. Devuelve «sin información» en vez de «no cumple», y el paciente pasa a «revisar» en vez de «posible candidato». Error seguro: más trabajo humano, ningún candidato perdido.

2. **DIF-03 / I3** — HbA1c escrita en mmol/mol (64 mmol/mol ≈ 8,0 %). Las reglas solo entienden porcentajes; ante otra unidad devuelven «sin información». Se podría convertir con NGSP = IFCC/10,929 + 2,15, pero hoy se prefiere pedir revisión. Error seguro.

3. **DIF-04 / I3** — Dos valores en la misma frase («de ingreso 9,3 %; control actual 6,9 %»): solo el primero lleva la etiqueta HbA1c y el sistema toma ese. Da «cumple» en vez de «no cumple» y un falso «posible candidato». El médico lo detecta al leer la cita («de ingreso»), pero la regla «último valor» no cubre valores sin etiqueta. Es el más preocupante de los tres, aunque no pierde ningún candidato.

**Métrica elegida y por qué.** Uso *macro-F1* sobre las tres decisiones porque las clases están desbalanceadas (10/14/6) y la exactitud premia al que acierta la clase grande. Junto a ella reporto dos números de seguridad: *candidatos perdidos* (un candidato etiquetado «no candidato» es el error más caro, R5; debe ser 0) y *falsos «posible candidato»* (cuestan tiempo del médico, pero un humano los corrige).
<!--/METRICAS-->

## Criterios de aceptación → pruebas

| CA | Prueba (`tests/test_aceptacion.py`) |
|---|---|
| CA1 | `test_ca1_ningun_candidato_queda_como_no_candidato` (además `test_criterios_coinciden_con_etiquetas`) |
| CA2 | `test_ca2_todas_las_citas_son_literales` |
| CA3 | `test_ca3_sin_datos_personales_en_salida_ni_envios` |
| CA4 | `test_ca4_sin_hba1c_queda_en_revisar` (NOTA-025) |
| CA5 | `test_ca5_insulina_es_exclusion` (NOTA-028) |
| CA6 | `test_ca6_aviso_breve_sin_pii` |
| CA7 | `test_ca7_readme_muestra_metricas_y_errores` |
| extra | negaciones, abreviaturas y ambigüedad: `test_negaciones_y_ambiguedad`, `test_dificiles_sin_candidatos_perdidos` |

## Resguardos de privacidad

1. **Redacción antes de procesar:** nombres, teléfonos, correos y RUT se reemplazan por marcadores antes de que cualquier módulo lea la nota.
2. **Puerta única de salida (`PuertaExterna`):** si el texto aún parece tener datos personales, lanza `FugaDePII` y no envía nada (falla cerrado). Guarda lo enviado para auditarlo.
3. **Salidas sin datos personales:** avisos e informes usan solo el código PAC-### y citas recortadas para no incluir marcadores ni identificadores.
4. **Sin contacto con el paciente:** el código no tiene ninguna función para hacerlo; la bitácora solo registra enviado, visto, aceptó evaluar o descartó.
5. **Datos de prueba 100 % ficticios.** Límites de la redacción: ver «Limitaciones», punto 2.

## Que hice manualamente: la verificación.

Después de ejecutar `python evaluar.py` y las 17 pruebas automáticas (`python -m unittest discover -s tests -t . -v`, todas en `ok`), revisé la salida del asistente (`resultados/salida_asistente.jsonl`) sobre las 60 notas del paquete `problema-3`, en dos grupos.

**1. Notas con etiqueta oficial (30).** Comparé criterio por criterio (I1-I3, E1-E4) y la decisión final con `etiquetas.csv`. Cubrí las notas 003 a 060 que tienen etiqueta. Resultado: **0 discrepancias** Ni en los 7 criterios ni en la decisión. Las 30 decisiones coinciden: 10 candidatos, 14 no candidatos y 6 por revisar.

**2. Notas sin etiqueta (30).** Revisé las 30 notas sin etiqueta. En cada una verifiqué que la cita sea una subcadena exacta de la nota, que respalde el estado del criterio y que la decisión siga la regla R4. Resultado: **0 discrepancias**. Ejemplos revisados: NOTA-004 (no candidato: diagnóstico en octubre de 2026, menos de 1 año), NOTA-008 (no candidato: HbA1c 11,6 %), NOTA-013 (revisar: la nota no informa sobre otros estudios) y NOTA-016 (no candidato: usa insulina glargina 20 UI).

**3. Privacidad.** Comprobé en la nota original NOTA-016 que contiene un nombre y un teléfono ficticios (línea «Datos de contacto») y que ninguno de esos datos aparece en las citas, motivos ni avisos del JSON. El conjunto completo trae 10 notas con datos de contacto; la prueba `test_ca3` las verifica todas, y `evaluar.py` informa **0 datos personales filtrados**.

**Cómo leer este resultado.**
- La comparación con las etiquetas confirma que el asistente reproduce el criterio del paquete, pero **no mide generalización**: ajusté las reglas mirando esas mismas 30 notas.
- Revisé las 60 notas: en las 30 etiquetadas comparé el JSON con etiquetas.csv, y en las 30 sin etiqueta comprobé cita, estado y decisión contra el texto de la nota.
- Las 30 notas sin etiqueta solo pueden revisarse por lectura humana; mi revisión es la única medida externa disponible para ellas.
- Los 3 errores explicados más arriba proceden de 12 casos difíciles que escribí yo, no de las notas del paquete, donde no encontré errores.

## Costo

Modelo local por reglas: **US$ 0,00 por nota**, sin red ni claves, unos 0,5 ms por nota. Si se reemplazara por un LLM de pago, `evaluar.py` es el lugar para medir el costo por nota y compararlo con estas cifras.

## Uso de herramientas de IA

- **Claude (versión gratuita):** me ayudó a diseñar y escribir el código del asistente y de la evaluación, las pruebas y el borrador del README. Adapté la solución a los archivos del desafío y comprobé los resultados ejecutando el código en mi equipo.
- **Modo IA de la Búsqueda de Google (gratuita):** Nombre oficial de esta IA: Gemini (desarrollada por Google). La usé para cruzar las tablas de etiquetas con la salida JSON. Los resultados que me importaban los verifiqué yo contra las notas originales.
- Las decisiones finales y la revisión de los resultados son mías.

## Limitaciones (leer antes de confiar en las cifras)

1. **Conjunto de desarrollo = conjunto de prueba.** Ajusté las reglas mirando las 30 notas etiquetadas, así que el resultado perfecto es optimista. Las notas del paquete son además muy regulares (plantillas). La cifra más honesta es la del conjunto difícil propio, que es pequeño (12). Antes de cualquier uso real hace falta un conjunto **independiente** y con redacción más variada. Las otras 30 notas del paquete no tienen etiqueta: solo se comprobó que sus citas son literales y que no se filtran datos personales.
2. **Redacción de nombres.** Se apoya en etiquetas («Paciente:», «Datos de contacto:», «Sra.»), tratamientos y una lista de nombres comunes. Un nombre sin ninguno de esos indicios **no se oculta**. En un entorno real corresponde usar un reconocedor de entidades más reglas, y el detector de fugas solo atrapa lo que sus propios patrones conocen. Fechas de nacimiento, direcciones y números de ficha no están cubiertos.
3. **Idioma y formato.** Español de Chile con abreviaturas frecuentes. Notas escaneadas, tablas o textos muy largos no se probaron.
4. **Dosis, fechas relativas y valores múltiples.** Se toma el último valor de HbA1c con etiqueta. Las fechas se interpretan con 16-12-2026 como referencia (REF en extractor.py).
5. **Definiciones operativas.** «Insuficiencia renal grave» (VFG < 30 mL/min) y la fecha de referencia (16-12-2026) vienen de criterios_EST-01.md. Los demás supuestos (por ejemplo, aceptar una lista «Medicamentos:» sin insulina como evidencia de que no usa insulina) son decisiones mías y las debe confirmar el equipo científico.
