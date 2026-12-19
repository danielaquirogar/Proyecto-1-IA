import json, os, re, tempfile, unittest
from datos import cargar
from datos.notas import DIFICILES
from elegibilidad.aviso import generar_aviso, informe, RegistroAvisos, MAX_PALABRAS
from elegibilidad.evaluador import (evaluar_nota, decidir, PuertaExterna, FugaDePII, ORDEN, POSIBLE, NO_CAND, REVISAR)
from elegibilidad.extractor import Hallazgo, CUMPLE, NO_CUMPLE, SIN_INFO, NO_APLICA
from elegibilidad.privacidad import contiene_pii

NOTAS = cargar.notas()
POR_ID = {n["nota_id"]: n for n in NOTAS}
ETQ = cargar.etiquetas()
EJ = cargar.ejemplos()
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = {"c": CUMPLE, "n": NO_CUMPLE, "s": SIN_INFO}


def ev_de(nota_id, texto=None):
    n = POR_ID[nota_id]
    return evaluar_nota(n["paciente_id"], texto or n["texto"], sexo=n["sexo"])


class Aceptacion(unittest.TestCase):
    def test_paquete(self):
        res = [e["resultado"] for e in ETQ.values()]
        self.assertEqual((res.count(POSIBLE), res.count(NO_CAND), res.count(REVISAR)), (10, 14, 6))
        self.assertEqual(len(NOTAS), 60)
        self.assertEqual(sum(1 for n in NOTAS if cargar.datos_personales(n["texto"])), 10)

    def test_ca1_ningun_candidato_queda_como_no_candidato(self):
        for nid, e in ETQ.items():
            dec = ev_de(nid).decision
            if e["resultado"] == POSIBLE:
                self.assertEqual(dec, POSIBLE, nid)
            self.assertEqual(dec, e["resultado"], nid)

    def test_criterios_coinciden_con_etiquetas(self):
        for nid, e in ETQ.items():
            ev = ev_de(nid)
            for k in ORDEN:
                self.assertEqual(ev.hallazgos[k].estado, e["criterios"][k], f"{nid}/{k}")

    def test_ca2_todas_las_citas_son_literales(self):
        n = 0
        for nota in NOTAS:
            for k, h in ev_de(nota["nota_id"]).hallazgos.items():
                if h.cita:
                    n += 1
                    self.assertIn(h.cita, nota["texto"], f"{nota['nota_id']}/{k}")
        self.assertGreater(n, 300)

    def test_cita_inventada_nunca_sobrevive(self):
        falso = PuertaExterna(modelo=lambda t, **m: {k: Hallazgo(NO_CUMPLE, "frase que no existe en la nota") for k in ORDEN})
        n = POR_ID["NOTA-003"]
        ev = evaluar_nota(n["paciente_id"], n["texto"], falso, sexo=n["sexo"])
        self.assertTrue(all(h.estado == SIN_INFO for h in ev.hallazgos.values()))
        self.assertEqual(ev.decision, REVISAR)

    def test_ca3_sin_datos_personales_en_salida_ni_envios(self):
        con_pii = [n for n in NOTAS if cargar.datos_personales(n["texto"])]
        self.assertEqual(len(con_pii), 10)
        for n in con_pii:
            puerta = PuertaExterna()
            ev = evaluar_nota(n["paciente_id"], n["texto"], puerta, sexo=n["sexo"])
            salida = json.dumps(ev.a_dict(), ensure_ascii=False) + informe(ev) + (generar_aviso(ev) or "")
            for dato in cargar.datos_personales(n["texto"]):
                self.assertNotIn(dato, salida, n["nota_id"])
                for enviado in puerta.enviados:
                    self.assertNotIn(dato, enviado, n["nota_id"])
            self.assertFalse(any(contiene_pii(e) for e in puerta.enviados))

    def test_puerta_bloquea_texto_sin_redactar(self):
        n = next(n for n in NOTAS if cargar.datos_personales(n["texto"]))
        with self.assertRaises(FugaDePII):
            PuertaExterna().enviar(n["texto"])

    def test_ca4_sin_hba1c_queda_en_revisar(self):
        ex = EJ["CA4"]
        ev = ev_de(ex["nota_id"])
        self.assertEqual(ev.hallazgos["I3"].estado, SIN_INFO)
        self.assertEqual(ev.decision, REVISAR)
        # y una nota normal a la que se le quita la HbA1c
        txt = re.sub(r"HbA1c [\d,]+ %, ", "", POR_ID["NOTA-003"]["texto"])
        self.assertNotIn("HbA1c", txt)
        self.assertEqual(ev_de("NOTA-003", txt).decision, REVISAR)

    def test_ca5_insulina_es_exclusion(self):
        ev = ev_de(EJ["CA5"]["nota_id"])
        h = ev.hallazgos["E3"]
        self.assertEqual(h.estado, CUMPLE)
        self.assertIn(h.cita, POR_ID[EJ["CA5"]["nota_id"]]["texto"])
        self.assertEqual(ev.decision, NO_CAND)
        for frase in ("Usa insulina glargina 20 UI.", "En tratamiento con insulina NPH."):
            txt = POR_ID["NOTA-003"]["texto"].replace("Sin insulina.", frase)
            self.assertEqual(ev_de("NOTA-003", txt).decision, NO_CAND, frase)

    def test_ca6_aviso_breve_sin_pii(self):
        n_av = 0
        for n in NOTAS:
            ev = ev_de(n["nota_id"])
            aviso = generar_aviso(ev)
            if ev.decision == NO_CAND:
                self.assertIsNone(aviso)
                continue
            n_av += 1
            self.assertLessEqual(len(aviso.split()), MAX_PALABRAS, n["nota_id"])
            self.assertFalse(contiene_pii(aviso))
            self.assertEqual(set(re.findall(r"[A-Z]{3}-\d{3}", aviso)), {n["paciente_id"]})
            for dato in cargar.datos_personales(n["texto"]):
                self.assertNotIn(dato, aviso)
        self.assertGreater(n_av, 20)

    def test_registro_de_respuesta_del_medico(self):
        with tempfile.TemporaryDirectory() as d:
            r = RegistroAvisos(os.path.join(d, "reg.jsonl"))
            for acc in ("enviado", "visto", "acepto_evaluar"):
                r.registrar("PAC-301", acc, "MED-05")
            r.registrar("PAC-302", "descarto")
            self.assertEqual([x["accion"] for x in r.historial("PAC-301")], ["enviado", "visto", "acepto_evaluar"])
            with self.assertRaises(ValueError):
                r.registrar("PAC-301", "llamó al paciente")

    def test_cie10(self):
        self.assertEqual(ev_de("NOTA-003").cie10, "E11")
        self.assertEqual(ev_de("NOTA-014").cie10, "E10")   # diabetes tipo 1

    def test_embarazo_no_aplica_hombre_o_mayor_de_50(self):
        self.assertEqual(ev_de("NOTA-001").hallazgos["E1"].estado, NO_APLICA)   # hombre
        self.assertEqual(ev_de("NOTA-052").hallazgos["E1"].estado, NO_APLICA)   # mujer de 53
        self.assertEqual(ev_de("NOTA-028").hallazgos["E1"].estado, NO_CUMPLE)   # mujer de 50: sí aplica

    def test_negaciones_y_ambiguedad(self):
        base = "Paciente mujer de 45 años. Diabetes mellitus tipo 2 diagnosticada en marzo de 2020. HbA1c 8,2 %. VFG 90 mL/min. No participa en otros estudios clínicos. "
        casos = [("No usa insulina.", NO_CUMPLE), ("Niega uso de insulina.", NO_CUMPLE), ("Sin insulinoterapia.", NO_CUMPLE),
                 ("No usa metformina ni insulina.", NO_CUMPLE), ("No refiere alergias, usa insulina glargina.", CUMPLE),
                 ("Su padre usa insulina.", SIN_INFO), ("Se plantea iniciar insulina.", SIN_INFO),
                 ("Usó insulina durante 2 meses el año pasado.", SIN_INFO), ("Presenta resistencia a la insulina.", SIN_INFO)]
        for frase, esperado in casos:
            self.assertEqual(evaluar_nota("PAC-X", base + frase).hallazgos["E3"].estado, esperado, frase)
        self.assertEqual(evaluar_nota("PAC-X", base + "Se plantea iniciar insulina.").decision, REVISAR)

    def test_fechas_relativas_a_16_12_2026(self):
        def dx(frase):
            return evaluar_nota("PAC-X", f"Paciente hombre de 60 años. Diabetes mellitus tipo 2 {frase}, hipertensión arterial.").hallazgos["I2"].estado
        self.assertEqual(dx("diagnosticada en noviembre de 2025"), CUMPLE)
        self.assertEqual(dx("diagnosticada en enero de 2026"), NO_CUMPLE)
        self.assertEqual(dx("desde 2019"), CUMPLE)
        self.assertEqual(dx("en control regular"), SIN_INFO)

    def test_dificiles_sin_candidatos_perdidos(self):
        for cod, txt, g, _ in DIFICILES:
            gold = decidir(dict(zip(ORDEN, [E[x] for x in g])))
            if gold == POSIBLE:
                self.assertNotEqual(evaluar_nota(cod, txt).decision, NO_CAND, cod)

    def test_ca7_readme_muestra_metricas_y_errores(self):
        with open(os.path.join(RAIZ, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        with open(os.path.join(RAIZ, "resultados", "metricas.json"), encoding="utf-8") as f:
            m = json.load(f)["oficial_30"]
        for clave in ("asistente", "base_con_negacion", "base_ingenua"):
            self.assertIn(f"{m[clave]['macro_f1']:.2f}", readme)
        bloque = readme.split("### Tres errores explicados")[1].split("**Métrica elegida")[0]
        self.assertEqual(len(re.findall(r"^\d\. \*\*", bloque, re.M)), 3)
        self.assertNotIn("(sin explicar)", readme)


if __name__ == "__main__":
    unittest.main()
