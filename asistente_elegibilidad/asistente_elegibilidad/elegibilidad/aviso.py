"""R7: aviso breve al médico (<= 60 palabras, solo PAC-###), informe con citas y registro de respuesta.
Este módulo NO tiene ninguna función para contactar al paciente."""
import json
from datetime import datetime, timezone
from .evaluador import ORDEN, CRITERIOS, POSIBLE, NO_CAND, Evaluacion
from .extractor import CUMPLE, NO_CUMPLE, SIN_INFO, NO_APLICA

CORTOS = {"I1": "edad", "I2": "diagnóstico >= 1 año", "I3": "HbA1c", "E1": "sin embarazo",
          "E2": "sin insuficiencia renal grave", "E3": "sin insulina", "E4": "sin otro estudio reciente"}
MAX_PALABRAS = 60


def _satisfecho(k, h):
    return h.estado == CUMPLE if k.startswith("I") else h.estado in (NO_CUMPLE, NO_APLICA)


def generar_aviso(ev: Evaluacion):
    if ev.decision == NO_CAND:
        return None
    ok = [CORTOS[k] for k in ORDEN if _satisfecho(k, ev.hallazgos[k])]
    falta = [CORTOS[k] for k in ORDEN if ev.hallazgos[k].estado == SIN_INFO]
    etiqueta = "posible candidato" if ev.decision == POSIBLE else "faltan datos para decidir"
    txt = (f"{ev.codigo}: {etiqueta} para EST-01. Cumple: {', '.join(ok) or 'ninguno aún'}. "
           f"Falta verificar: {', '.join(falta) or 'nada'}. Evidencia textual en el informe {ev.codigo}. "
           f"La decisión de conversar con el paciente es suya.")
    if len(txt.split()) > MAX_PALABRAS:   # respaldo: códigos en vez de nombres
        txt = (f"{ev.codigo}: {etiqueta} para EST-01. Cumple: {', '.join(k for k in ORDEN if _satisfecho(k, ev.hallazgos[k])) or 'ninguno'}. "
               f"Falta: {', '.join(k for k in ORDEN if ev.hallazgos[k].estado == SIN_INFO) or 'nada'}. Ver informe {ev.codigo}.")
    return txt


def informe(ev: Evaluacion) -> str:
    """Detalle para el médico y el equipo científico: estado + cita textual por criterio."""
    filas = [f"Informe {ev.codigo} - decisión del asistente: {ev.decision} (CIE-10: {ev.cie10 or 'n/d'})", ""]
    for k in ORDEN:
        h = ev.hallazgos[k]
        cita = f"«{h.cita}»" if h.cita else f"(falta dato: {h.motivo})"
        filas.append(f"- {k} {CRITERIOS[k]}: {h.estado.upper()} {cita}")
    return "\n".join(filas)


class RegistroAvisos:
    """Bitácora (JSONL) de lo que ocurre con cada aviso: enviado, visto, aceptó evaluar o descartó."""
    ACCIONES = {"enviado", "visto", "acepto_evaluar", "descarto"}

    def __init__(self, ruta):
        self.ruta = ruta

    def registrar(self, codigo: str, accion: str, medico: str = "MED-000"):
        if accion not in self.ACCIONES:
            raise ValueError(f"acción inválida: {accion}")
        reg = {"cuando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "codigo": codigo, "accion": accion, "medico": medico}
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
        return reg

    def historial(self, codigo=None):
        try:
            with open(self.ruta, encoding="utf-8") as f:
                regs = [json.loads(x) for x in f if x.strip()]
        except FileNotFoundError:
            return []
        return [r for r in regs if codigo in (None, r["codigo"])]
