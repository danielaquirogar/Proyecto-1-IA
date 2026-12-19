"""R8: reglas simples de palabras clave para comparar. Operan sobre el texto ya redactado."""
import re

_EXCL = [r"insulina", r"embaraz", r"insuficiencia renal|nefropat|hemodi", r"estudio|ensayo"]
_NEG = re.compile(r"\b(?:no|sin|niega|descart\w*|negativ\w*)\b", re.I)


def _oraciones(t):
    return [s for s in re.split(r"(?<!\d)\.(?!\d)|;|\n", t) if s.strip()]


def _clasificar(texto, usar_negacion):
    t = texto
    for s in _oraciones(t):
        for kw in _EXCL:
            if re.search(kw, s, re.I) and not (usar_negacion and _NEG.search(s)):
                return "no candidato"
    edad = re.search(r"(\d{1,3})\s*años", t, re.I)
    hba = re.search(r"(?:hba1c|a1c|hemoglobina glic\w+)\D{0,25}?(\d{1,2}(?:[.,]\d)?)", t, re.I)
    dm2 = re.search(r"diabetes\s+(?:mellitus\s+)?tipo\s+2|\bDM\s?-?2\b", t, re.I)
    if not (edad and hba and dm2):
        return "revisar"
    e, h = int(edad.group(1)), float(hba.group(1).replace(",", "."))
    return "posible candidato" if 40 <= e <= 75 and 7.5 <= h <= 10 else "no candidato"


def base_ingenua(texto):
    """Cualquier palabra clave de exclusión => no candidato (no entiende negaciones)."""
    return _clasificar(texto, usar_negacion=False)


def base_con_negacion(texto):
    """Igual, pero ignora la palabra clave si su oración contiene no/sin/niega/descarta."""
    return _clasificar(texto, usar_negacion=True)
