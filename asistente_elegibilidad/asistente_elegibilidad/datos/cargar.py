"""Carga el paquete del desafío (datos/problema-3): notas, etiquetas y ejemplos de aceptación."""
import csv, json, os, re

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "problema-3")
COLUMNAS = {"I1": "edad", "I2": "diagnostico", "I3": "hba1c", "E1": "embarazo",
            "E2": "renal", "E3": "insulina", "E4": "otro_estudio"}
ESTADO = {"cumple": "cumple", "no_cumple": "no cumple", "sin_info": "sin información", "no_aplica": "no aplica"}
RESULTADO = {"candidato": "posible candidato", "no_candidato": "no candidato", "revisar": "revisar"}


def notas():
    with open(os.path.join(DIR, "notas_clinicas.csv"), encoding="utf-8-sig", newline="") as f:
        return [dict(r, sexo=int(r["sexo_biologico_codigo"])) for r in csv.DictReader(f)]


def etiquetas():
    with open(os.path.join(DIR, "etiquetas.csv"), encoding="utf-8-sig", newline="") as f:
        out = {}
        for r in csv.DictReader(f):
            out[r["nota_id"]] = {"resultado": RESULTADO[r["resultado"]],
                                 "criterios": {k: ESTADO[r[c]] for k, c in COLUMNAS.items()}}
        return out


def ejemplos():
    with open(os.path.join(DIR, "ejemplos_aceptacion.json"), encoding="utf-8") as f:
        return json.load(f)


def datos_personales(texto):
    """Datos inventados de la línea «Datos de contacto: …» (solo para PROBAR que no se filtran)."""
    m = re.search(r"Datos de contacto: ([^,]+), (?:teléfono (\+[\d ]+)|correo (\S+?))\.(?:\s|$)", texto)
    return [x for x in m.groups() if x] if m else []
