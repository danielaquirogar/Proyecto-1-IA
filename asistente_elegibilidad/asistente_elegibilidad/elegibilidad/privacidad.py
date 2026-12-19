"""R6: ocultar datos personales (nombres, teléfonos, correos, RUT) ANTES de procesar la nota,
y detector de fugas que bloquea cualquier envío a un modelo externo si queda algo."""
import re

_APE = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
_NOMBRES = ("María|Juan|Carlos|Patricia|Luis|Marta|Ana|Jorge|Roberto|Camila|Hugo|Elena|Fernando|José|Pedro|"
            "Carmen|Rosa|Andrea|Claudia|Cristian|Daniel|Francisco|Gabriela|Ignacio|Javiera|Manuel|Miguel|"
            "Paola|Sergio|Sofía|Verónica|Víctor|Alejandra|Felipe|Lorena|Mónica|Nicolás|Pablo|Rodrigo|Silvia")

# El orden importa: primero identificadores estructurados, después nombres.
PATRONES = [
    ("CORREO", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("RUT", re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")),
    ("TELEFONO", re.compile(r"(?<![\d,.])(?:\+?56[\s-]?)?9[\s-]?\d{4}[\s-]?\d{4}\b"
                            r"|(?<![\d,.])(?:2|4[1-5])[\s-]?\d{3}[\s-]?\d{4}\b")),
    ("NOMBRE", re.compile(rf"(?:\b(?:Sr|Sra|Srta|Dr|Dra)\.|\b(?:Don|Doña)\b)\s+{_APE}(?:\s+{_APE}){{0,3}}")),
    ("NOMBRE", re.compile(rf"(?i:\b(?:nombre|paciente|pcte|datos\s+de\s+contacto)\s*:)\s*{_APE}(?:\s+{_APE}){{1,3}}")),
    ("NOMBRE", re.compile(rf"\b(?:{_NOMBRES})(?:\s+{_APE}){{1,3}}")),
]
_MARCAS = re.compile(r"\[(?:NOMBRE|RUT|TELEFONO|CORREO)\]")


def redactar(texto: str) -> str:
    for etiqueta, rx in PATRONES:
        texto = rx.sub(f"[{etiqueta}]", texto)
    return texto


def contiene_pii(texto: str) -> bool:
    """Detector de fugas (fail-closed): True si todavía parece haber datos personales."""
    sondeo = _MARCAS.sub(" ", texto)
    return any(rx.search(sondeo) for _, rx in PATRONES)
