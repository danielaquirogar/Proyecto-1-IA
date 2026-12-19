"""Pipeline: redactar (R6) -> puerta externa -> verificar citas (R3) -> decidir (R4/R5)."""
from dataclasses import dataclass
from typing import Dict, Optional
from .privacidad import redactar, contiene_pii
from .extractor import extraer, codificar_cie10, Hallazgo, CUMPLE, NO_CUMPLE, SIN_INFO, NO_APLICA

INCLUSION = ["I1", "I2", "I3"]
EXCLUSION = ["E1", "E2", "E3", "E4"]
ORDEN = INCLUSION + EXCLUSION
CRITERIOS = {
    "I1": "Edad 40 a 75 años", "I2": "Diabetes tipo 2 diagnosticada hace >= 1 año",
    "I3": "HbA1c entre 7,5 % y 10 %", "E1": "Embarazo (exclusión)",
    "E2": "Insuficiencia renal grave (exclusión)", "E3": "Uso de insulina (exclusión)",
    "E4": "Otro estudio en los últimos 6 meses (exclusión)"}
POSIBLE, NO_CAND, REVISAR = "posible candidato", "no candidato", "revisar"


class FugaDePII(Exception):
    pass


class PuertaExterna:
    """Único punto de salida hacia un modelo (local o externo). Bloquea si queda algún dato personal
    y registra exactamente lo enviado, para poder auditarlo (CA3)."""
    def __init__(self, modelo=extraer):
        self.modelo = modelo
        self.enviados = []

    def enviar(self, texto_redactado: str, **meta):
        if contiene_pii(texto_redactado):
            raise FugaDePII("Se bloqueó el envío: el texto aún parece contener datos personales.")
        self.enviados.append(texto_redactado)
        return self.modelo(texto_redactado, **meta)   # meta: solo códigos (p. ej. sexo N231), nunca texto libre


@dataclass
class Evaluacion:
    codigo: str
    decision: str
    hallazgos: Dict[str, Hallazgo]
    cie10: Optional[str]

    def a_dict(self):
        return {"codigo": self.codigo, "decision": self.decision, "cie10": self.cie10,
                "criterios": {k: {"criterio": CRITERIOS[k], "estado": h.estado, "cita": h.cita, "motivo": h.motivo}
                              for k, h in self.hallazgos.items()}}


def decidir(estados: Dict[str, str]) -> str:
    """R4 + R5. `estados`: id -> 'cumple' | 'no cumple' | 'sin información'."""
    if any(estados[i] == NO_CUMPLE for i in INCLUSION) or any(estados[e] == CUMPLE for e in EXCLUSION):
        return NO_CAND
    if all(estados[i] == CUMPLE for i in INCLUSION) and all(estados[e] in (NO_CUMPLE, NO_APLICA) for e in EXCLUSION):
        return POSIBLE
    return REVISAR


def cita_es_literal(cita, original, redactada) -> bool:
    return bool(cita) and "[" not in cita and cita in redactada and cita in original


def _verificar(h: Hallazgo, original: str, redactada: str) -> Hallazgo:
    """R3: una cita que no está literalmente en la nota invalida el hallazgo (-> «sin información»)."""
    if h.estado == SIN_INFO:
        return Hallazgo(SIN_INFO, None, h.motivo)
    if h.estado == NO_APLICA and h.cita is None and h.motivo.startswith("metadato"):
        return h   # «no aplica» por el código de sexo: no hay frase que citar
    if not cita_es_literal(h.cita, original, redactada):
        return Hallazgo(SIN_INFO, None, "cita no verificable; se prefiere revisar")
    return h


def evaluar_nota(codigo: str, nota: str, puerta: Optional[PuertaExterna] = None, sexo: Optional[int] = None) -> Evaluacion:
    redactada = redactar(nota)
    puerta = puerta or PuertaExterna()
    crudo = puerta.enviar(redactada, **({"sexo": sexo} if sexo else {}))
    hallazgos = {k: _verificar(crudo[k], nota, redactada) for k in ORDEN}
    decision = decidir({k: h.estado for k, h in hallazgos.items()})
    return Evaluacion(codigo, decision, hallazgos, codificar_cie10(redactada))
