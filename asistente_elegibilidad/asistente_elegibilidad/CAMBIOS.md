# Qué cambié para adaptar la solución al paquete `problema-3` (paso a paso)

Cada paso indica el archivo, qué se cambió y por qué. Con esto puedes revisar o rehacer el cambio a mano.

1. **Copiar los datos** a `datos/problema-3/` (notas_clinicas.csv, etiquetas.csv, ejemplos_aceptacion.json, códigos N231) sin modificarlos.
2. **`datos/cargar.py` (nuevo).** Lee los CSV (UTF-8, coma), traduce las etiquetas del paquete (`candidato`, `no_cumple`, `sin_info`, `no_aplica`) a los estados del asistente y extrae los datos personales inventados solo para probar que no se filtran.
3. **`extractor.py` · fecha de referencia.** `REF = (2026, 12, 16)` (antes usaba solo el año 2026).
4. **`extractor.py` · diagnóstico.** Se agregó el formato «diagnosticada en *mes* de *año*»: se cuentan los meses hasta la fecha de referencia y se exigen 12 o más. «En control regular» (sin fecha) queda en «sin información».
5. **`extractor.py` · embarazo.** Nueva regla del estudio: si es hombre (código N231 `sexo_biologico_codigo` = 1, o la palabra en el texto) o tiene más de 50 años, el criterio queda **`no aplica`**. Una mujer de 50 años sí aplica. Se agregó el estado `NO_APLICA`.
6. **`extractor.py` · otro estudio.** Se entienden «Participa actualmente en el estudio ABC-n» (cumple la exclusión) y «Participó en un estudio que terminó en *mes* de *año*» (exclusión solo si terminó hace 6 meses o menos).
7. **`extractor.py` · insulina.** La lista «Medicamentos: …» sin insulina cuenta como evidencia de que no usa (antes solo «Tratamiento actual:»).
8. **`privacidad.py`.** Se agregó la etiqueta «Datos de contacto:» a la detección de nombres.
9. **`evaluador.py`.** Una exclusión se considera satisfecha si está `no cumple` **o** `no aplica`. `evaluar_nota` recibe `sexo` como metadato (solo un código, nunca texto libre). Si «no aplica» viene solo del código y no hay frase que citar, se acepta sin cita.
10. **`aviso.py`.** Cuenta `no aplica` como exclusión descartada. El aviso usa el `paciente_id` del CSV (PAC-3xx).
11. **`evaluar.py`.** Evalúa las 30 notas etiquetadas del paquete, ejecuta las 60, verifica citas y datos personales, escribe la bitácora de avisos (usa `medico_id`) y actualiza el README. Mis 12 casos difíciles se mantienen como prueba extra.
12. **`tests/test_aceptacion.py`.** Reescrito para usar las notas NOTA-025 (CA4) y NOTA-028 (CA5) de `ejemplos_aceptacion.json`, las 10 notas con datos personales (CA3) y las 30 etiquetas (CA1).
13. **README.** Se ajustaron las tablas de criterios, los límites y la descripción de datos; la sección de métricas la regenera `python evaluar.py`.

## Qué revisar tú a mano antes de entregar
- Ejecuta `python evaluar.py` y luego `python -m unittest discover -s tests -t . -v`.
- Lee `resultados/salida_asistente.jsonl` para 3 o 4 notas sin etiqueta y confirma que las citas y decisiones te parecen razonables.
- Los 3 errores explicados salen de mis casos difíciles, porque con las 30 notas oficiales no hay errores. Si prefieres errores del paquete oficial, escribe 2 o 3 notas nuevas con redacción distinta.
- Completa en el README tu nombre/fecha si el desafío lo pide.
