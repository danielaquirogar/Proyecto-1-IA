"""Evalúa el asistente contra las 30 notas etiquetadas del paquete y contra una regla simple (R8, CA1-CA7).
Uso:  python evaluar.py   -> imprime métricas, escribe resultados/ y actualiza la sección del README."""
import json, os, re, time
from elegibilidad.evaluador import (evaluar_nota, decidir, PuertaExterna, ORDEN, CRITERIOS, POSIBLE, NO_CAND, REVISAR, cita_es_literal)
from elegibilidad.privacidad import redactar
from elegibilidad.aviso import generar_aviso, informe, RegistroAvisos
from elegibilidad.linea_base import base_ingenua, base_con_negacion
from datos import cargar
from datos.notas import DIFICILES

CLASES = [POSIBLE, NO_CAND, REVISAR]
ESTADO_C = {"c": "cumple", "n": "no cumple", "s": "sin información"}
EQUIV = {frozenset(["no cumple", "no aplica"])}   # solo para MIS casos difíciles, escritos antes de existir «no aplica»

EXPLICACIONES = {
 ("DIF-02", "E4"): "La nota dice «Sin estudios». El sistema solo reconoce «estudio» junto a términos clínicos (ensayo, estudio clínico, otros estudios, participación en estudios) porque «estudios» también puede ser nivel educacional o exámenes. Devuelve «sin información» en vez de «no cumple», y el paciente pasa a «revisar» en vez de «posible candidato». Error seguro: más trabajo humano, ningún candidato perdido.",
 ("DIF-03", "I3"): "HbA1c escrita en mmol/mol (64 mmol/mol ≈ 8,0 %). Las reglas solo entienden porcentajes; ante otra unidad devuelven «sin información». Se podría convertir con NGSP = IFCC/10,929 + 2,15, pero hoy se prefiere pedir revisión. Error seguro.",
 ("DIF-04", "I3"): "Dos valores en la misma frase («de ingreso 9,3 %; control actual 6,9 %»): solo el primero lleva la etiqueta HbA1c y el sistema toma ese. Da «cumple» en vez de «no cumple» y un falso «posible candidato». El médico lo detecta al leer la cita («de ingreso»), pero la regla «último valor» no cubre valores sin etiqueta. Es el más preocupante de los tres, aunque no pierde ningún candidato.",
}


def f1_tabla(y_true, y_pred):
    cm = {a: {b: 0 for b in CLASES} for a in CLASES}
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    por = {}
    for c in CLASES:
        tp = cm[c][c]; fp = sum(cm[o][c] for o in CLASES if o != c); fn = sum(cm[c][o] for o in CLASES if o != c)
        pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
        por[c] = {"precision": pr, "recall": rc, "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0}
    return {"matriz": cm, "por_clase": por, "macro_f1": sum(v["f1"] for v in por.values()) / 3,
            "exactitud": sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true),
            "candidatos_perdidos": cm[POSIBLE][NO_CAND], "falsos_candidatos": sum(cm[o][POSIBLE] for o in CLASES if o != POSIBLE)}


def correr(casos):
    """casos: lista de (id, codigo_paciente, texto, sexo|None, gold_estados{I1..E4})."""
    filas, errores, ct, co, ms = [], [], 0, 0, []
    for cid, cod, txt, sexo, gold in casos:
        t0 = time.perf_counter(); ev = evaluar_nota(cod, txt, sexo=sexo); ms.append((time.perf_counter() - t0) * 1000)
        red = redactar(txt); g_dec = decidir(gold)
        for k in ORDEN:
            h = ev.hallazgos[k]
            if h.cita:
                ct += 1; co += cita_es_literal(h.cita, txt, red)
            if h.estado != gold[k] and frozenset([h.estado, gold[k]]) not in EQUIV:
                errores.append({"id": cid, "criterio": k, "gold": gold[k], "sistema": h.estado, "cita": h.cita,
                                "decision_gold": g_dec, "decision_sistema": ev.decision})
        filas.append({"id": cid, "gold": g_dec, "sistema": ev.decision, "ingenua": base_ingenua(red),
                      "con_negacion": base_con_negacion(red), "ev": ev})
    return filas, errores, ct, co, ms


def resumen(casos):
    filas, errores, ct, co, ms = correr(casos)
    gold = [f["gold"] for f in filas]
    r = {"n": len(filas), "asistente": f1_tabla(gold, [f["sistema"] for f in filas]),
         "base_ingenua": f1_tabla(gold, [f["ingenua"] for f in filas]),
         "base_con_negacion": f1_tabla(gold, [f["con_negacion"] for f in filas]),
         "citas_literales": f"{co}/{ct}", "errores_criterio": errores, "ms_por_nota": sum(ms) / len(ms), "costo_por_nota_usd": 0.0,
         "por_criterio": {k: {"criterio": CRITERIOS[k], "aciertos": len(filas) - sum(e["criterio"] == k for e in errores), "total": len(filas)} for k in ORDEN}}
    return r, filas


def tabla_metodos(r):
    fila = lambda n, m: f"| {n} | {m['macro_f1']:.2f} | {m['exactitud']:.2f} | {m['por_clase'][POSIBLE]['recall']:.2f} | {m['candidatos_perdidos']} | {m['falsos_candidatos']} |"
    return "\n".join(["| Método | macro-F1 | Exactitud | Recall «posible candidato» | Candidatos perdidos (→ «no candidato») | Falsos «posible candidato» |",
                      "|---|---|---|---|---|---|", fila("**Asistente (reglas + verificación de citas)**", r["asistente"]),
                      fila("Regla simple de palabras clave (con negación básica)", r["base_con_negacion"]),
                      fila("Regla simple de palabras clave (ingenua)", r["base_ingenua"])])


def tabla_criterios(r):
    return "\n".join(["| Criterio | Aciertos |", "|---|---|"] + [f"| {k} {v['criterio']} | {v['aciertos']}/{v['total']} |" for k, v in r["por_criterio"].items()])


def tabla_errores(errores):
    orden = sorted(errores, key=lambda e: (e["decision_gold"] == e["decision_sistema"], e["id"]))[:3]
    out = ["| # | Caso | Criterio | Esperado | Obtuvo | Decisión esperada → obtenida |", "|---|---|---|---|---|---|"]
    ex = []
    for i, e in enumerate(orden, 1):
        out.append(f"| {i} | {e['id']} | {e['criterio']} | {e['gold']} | {e['sistema']} | {e['decision_gold']} → {e['decision_sistema']} |")
        ex.append(f"{i}. **{e['id']} / {e['criterio']}** — " + EXPLICACIONES.get((e["id"], e["criterio"]), "(sin explicar)"))
    return "\n".join(out) + "\n\n" + "\n\n".join(ex)


def main():
    notas, etq, ejem = cargar.notas(), cargar.etiquetas(), cargar.ejemplos()
    oficial = [(n["nota_id"], n["paciente_id"], n["texto"], n["sexo"], etq[n["nota_id"]]["criterios"]) for n in notas if n["nota_id"] in etq]
    propios = [(c, c, t, None, {k: ESTADO_C[x] for k, x in zip(ORDEN, g)}) for c, t, g, _ in DIFICILES]
    p, filas_p = resumen(oficial)
    d, filas_d = resumen(propios)
    # las 60 notas: salida, avisos, bitácora, citas y datos personales
    os.makedirs("resultados", exist_ok=True)
    bit = "resultados/bitacora_avisos.jsonl"
    if os.path.exists(bit): os.remove(bit)
    reg = RegistroAvisos(bit); n_avisos = fugas = citas_mal = 0; resultados60 = {}
    with open("resultados/salida_asistente.jsonl", "w", encoding="utf-8") as f:
        for n in notas:
            puerta = PuertaExterna(); ev = evaluar_nota(n["paciente_id"], n["texto"], puerta, sexo=n["sexo"])
            aviso = generar_aviso(ev); salida = json.dumps(ev.a_dict(), ensure_ascii=False) + informe(ev) + (aviso or "")
            fugas += sum(x in salida or any(x in e for e in puerta.enviados) for x in cargar.datos_personales(n["texto"]))
            red = redactar(n["texto"])
            citas_mal += sum(1 for h in ev.hallazgos.values() if h.cita and not cita_es_literal(h.cita, n["texto"], red))
            if aviso: n_avisos += 1; reg.registrar(ev.codigo, "enviado", n["medico_id"])
            resultados60[ev.decision] = resultados60.get(ev.decision, 0) + 1
            rec = ev.a_dict(); rec.update(nota_id=n["nota_id"], aviso=aviso); f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    todos = [dict(x, conjunto="oficial") for x in p["errores_criterio"]] + [dict(x, conjunto="propios difíciles") for x in d["errores_criterio"]]
    json.dump({"oficial_30": p, "dificiles_propios_12": d, "las_60_notas": {"decisiones": resultados60, "avisos": n_avisos, "fugas_de_datos_personales": fugas, "citas_no_literales": citas_mal}},
              open("resultados/metricas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(todos, open("resultados/errores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    crit_tot = {"por_criterio": {k: {"criterio": CRITERIOS[k], "aciertos": p["por_criterio"][k]["aciertos"] + d["por_criterio"][k]["aciertos"], "total": p["n"] + d["n"]} for k in ORDEN}}
    bloque = f"""<!--METRICAS-->
### Conjunto oficial: 30 notas etiquetadas (10 candidatos, 14 no candidatos, 6 por revisar)

{tabla_metodos(p)}

- Citas literales verificadas: **{p['citas_literales']}**. Costo por nota: **US$ 0,00** (modelo local, sin servicios pagados); {p['ms_por_nota']:.1f} ms por nota.
- Las 60 notas del paquete: decisiones {resultados60}; **{n_avisos} avisos** (posible candidato o revisar) registrados en `resultados/bitacora_avisos.jsonl`; **{fugas} datos personales** filtrados a salidas o envíos; **{citas_mal} citas no literales**.
- Que el asistente acierte las 30 notas **no demuestra que sea bueno**: desarrollé las reglas viendo estas notas (ver «Limitaciones»). Las otras 30 notas no tienen etiqueta, así que no se pueden medir.

### Casos difíciles propios: 12 notas que escribí (abreviaturas, negaciones, ambigüedad, familiares, unidades)

{tabla_metodos(d)}

### Análisis de errores por criterio (30 oficiales + 12 propias)

{tabla_criterios(crit_tot)}

### Tres errores explicados

{tabla_errores(d['errores_criterio'] + p['errores_criterio'])}

**Métrica elegida y por qué.** Uso *macro-F1* sobre las tres decisiones porque las clases están desbalanceadas (10/14/6) y la exactitud premia al que acierta la clase grande. Junto a ella reporto dos números de seguridad: *candidatos perdidos* (un candidato etiquetado «no candidato» es el error más caro, R5; debe ser 0) y *falsos «posible candidato»* (cuestan tiempo del médico, pero un humano los corrige).
<!--/METRICAS-->"""
    readme = open("README.md", encoding="utf-8").read()
    open("README.md", "w", encoding="utf-8").write(re.sub(r"<!--METRICAS-->.*<!--/METRICAS-->", lambda m: bloque, readme, flags=re.S))
    print(bloque)


if __name__ == "__main__":
    main()
