"""Extractor local por reglas (modelo local: sin red ni servicios pagados).
Solo ve texto YA redactado. Para cada criterio devuelve estado + cita textual.
Principio R5: ante la duda -> «sin información» (el paciente irá a «revisar»)."""
import re
from dataclasses import dataclass
from typing import Optional

CUMPLE, NO_CUMPLE, SIN_INFO, NO_APLICA = "cumple", "no cumple", "sin información", "no aplica"
REF = (2026, 12, 16)   # fecha de referencia del paquete (aaaa, mm, dd)
REF_ANIO = REF[0]
MESES = {m: i for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
_MES_ANIO = re.compile(r"\b(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+((?:19|20)\d{2})\b", re.I)


@dataclass
class Hallazgo:
    estado: str
    cita: Optional[str] = None
    motivo: str = ""
    valor: Optional[float] = None


NEG = {"no", "sin", "niega", "niegan", "descarta", "descartado", "descartada", "ni", "nunca", "ausencia"}
_NUM = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
        "ocho": 8, "nueve": 9, "diez": 10}
_PNUM = r"(\d+(?:[.,]\d+)?|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)"


def _num(x):
    x = x.lower()
    return _NUM[x] if x in _NUM else float(x.replace(",", "."))


# ---------- utilidades de texto ----------
_ORACION = re.compile(r"(?:[^.;\n]|\.(?=\d))+")
_CORTE_IZQ = re.compile(r", |: |\(")
_CORTE_DER = re.compile(r", |\)|\(")
_MARCA = re.compile(r"\[[A-ZÉ]+\]")


def _oraciones(t):
    return [(m.start(), m.end()) for m in _ORACION.finditer(t) if m.group().strip()]


def _oracion_de(t, pos):
    for a, b in _oraciones(t):
        if a <= pos < b:
            return a, b
    return 0, len(t)


def _clausula(t, a, b):
    sa, sb = _oracion_de(t, a)
    cortes = [m.end() for m in _CORTE_IZQ.finditer(t[sa:a])]
    ini = sa + (cortes[-1] if cortes else 0)
    m = _CORTE_DER.search(t, b, sb)
    return ini, (m.start() if m else sb)


def _ex(t, a, b):
    return t[a:b].strip()


def _cita(t, a, b):
    """Cláusula que contiene [a,b); nunca incluye marcadores de redacción."""
    ini, fin = _clausula(t, a, b)
    ini, fin = min(ini, a), max(fin, b)
    seg = t[ini:fin]
    lo, hi = 0, len(seg)
    for m in _MARCA.finditer(seg):
        if m.end() <= a - ini:
            lo = max(lo, m.end())
        elif m.start() >= b - ini:
            hi = min(hi, m.start())
    return seg[lo:hi].strip(" ,:;-()")


_SININFO = re.compile(r"\bsin\s+(?:información|datos|registros?)\b|\bno\s+se\s+(?:registra|dispone|cuenta|consigna)\b"
                      r"|\bno\s+consta\b|\bdesconoc\w*", re.I)
_FAM = re.compile(r"\b(?:padre|madre|hermanos?|hermanas?|abuel[oa]s?|familiar(?:es)?|hij[oa]s?|espos[oa]|"
                  r"acompa[ñn]\w*|tí[oa]s?)\b", re.I)
_HEDGE = re.compile(r"\b(?:evalu\w+|consider\w+|se\s+plantea\w*|plantear\w*|posible\w*|probable\w*|podr[ií]a\w*|"
                    r"eventual\w*|iniciar|inicio\s+de|planific\w+|planea\w*|programad[oa]|si\s+no\s+mejora|"
                    r"candidat[oa]\s+a|indicaci[oó]n\s+de)\b", re.I)
_HIST = re.compile(r"\b(?:us[oó]|usaba|utiliz[oó]|recibi[oó]|tuvo|suspend\w+|previamente|antes\s+de|"
                   r"en\s+el\s+pasado|ya\s+no)\b", re.I)
_PRES = re.compile(r"\b(?:actualmente|usa|utiliza|recibe|en\s+tratamiento|desde\s+hace)\b", re.I)
_POST = re.compile(r"\s*(?:\w+\s+){0,2}?(?:negativ[oa]|descartad[oa]|ausente)\b", re.I)


def _neg_pre(t, a, sa):
    ini = max(sa, a - 45)
    previo = t[ini:a]
    cortes = [m.end() for m in re.finditer(r", |: |\(", previo)]
    off = cortes[-1] if cortes else 0
    for m in list(re.finditer(r"\w+", previo[off:]))[-5:]:
        if m.group().lower() in NEG:
            return ini + off + m.start()
    return None


def _neg_post(t, b, sb):
    m = _POST.match(t, b, min(sb, b + 35))
    return m.end() if m else None


def _clasificar(t, a, b, familia=False, historico=True):
    """Clasifica UNA mención: ('c', cita) presente, ('n', cita) negada, ('a', None) ambigua, o None (ignorar)."""
    sa, sb = _oracion_de(t, a)
    sent = t[sa:sb]
    ci, cf = _clausula(t, a, b)
    if _SININFO.search(sent):
        return "a", None
    if familia and _FAM.search(sent):
        return None
    if _HEDGE.search(t[ci:cf]):
        return "a", None
    ni = _neg_pre(t, a, sa)
    if ni is not None:
        return "n", _cita(t, min(a, ni), b)
    nf = _neg_post(t, b, sb)
    if nf is not None:
        return "n", _cita(t, a, max(b, nf))
    if historico and _HIST.search(t[ci:cf]) and not _PRES.search(sent):
        return "a", None
    return "c", _cita(t, a, b)


def _combinar(ev, vacio):
    cs = [e for e in ev if e[0] == "c"]
    ns = [e for e in ev if e[0] == "n"]
    asn = [e for e in ev if e[0] == "a"]
    if cs and ns:
        return Hallazgo(SIN_INFO, None, "evidencia contradictoria")
    if cs:
        return Hallazgo(CUMPLE, cs[0][1])
    if ns and asn:
        return Hallazgo(SIN_INFO, None, "evidencia ambigua")
    if ns:
        return Hallazgo(NO_CUMPLE, ns[0][1])
    return Hallazgo(SIN_INFO, None, vacio + (" (mención ambigua)" if asn else ""))


# ---------- I1: edad 40-75 ----------
_EDAD_RX = [
    re.compile(r"(?<![\d,.])(\d{1,3})\s*años(?:\s+de\s+edad)?(?!\s+de\s+(?:evoluci|diagn|tratamiento|enfermedad|control|DM|diabet))", re.I),
    re.compile(r"\bedad\s*[:=]?\s*(\d{1,3})\b", re.I),
    re.compile(r"(?<![\d,.])(\d{2})a\b", re.I),
]


def _edad(t):
    cands = []
    for rx in _EDAD_RX:
        for m in rx.finditer(t):
            v = int(m.group(1))
            if not 0 < v <= 120:
                continue
            if re.search(r"(?:hace|durante|por|desde)\s+$", t[max(0, m.start() - 9):m.start()].lower()):
                continue
            ci, cf = _clausula(t, m.start(), m.end())
            if _FAM.search(t[ci:cf]):
                continue
            cands.append((m.start(), m.end(), v))
    if not cands:
        return Hallazgo(SIN_INFO, None, "no se encontró la edad")
    a, b, v = min(cands)
    return Hallazgo(CUMPLE if 40 <= v <= 75 else NO_CUMPLE, _ex(t, a, b), f"{v} años", v)


# ---------- I2: diabetes tipo 2 con diagnóstico >= 1 año ----------
_DM2 = re.compile(r"\bDM\s?-?\s?(?:2|II)\b|\bdiabetes(?:\s+mellitus)?\s+(?:tipo\s+)?(?:2|II|dos)\b|\bE11\b", re.I)
_DM1 = re.compile(r"\bDM\s?-?\s?(?:1|I)\b|\bdiabetes(?:\s+mellitus)?\s+(?:tipo\s+)?(?:1|I|uno)\b|\bE10\b", re.I)
_DX_KW = re.compile(r"diabet|\bDM|\bdx\b|diagn[oó]st|debut|evoluci", re.I)
_HACE = re.compile(rf"\bhace\s+{_PNUM}\s+(años?|meses|mes)\b", re.I)
_EVOL = re.compile(rf"\b{_PNUM}\s+años?\s+de\s+evoluci[oó]n|evoluci[oó]n\s+de\s+{_PNUM}\s+años?", re.I)
_ANIO = re.compile(r"\b(?:desde|en|dx|debut\w*|diagnosticad[oa])\s+(?:el\s+)?(?:año\s+)?((?:19|20)\d{2})\b", re.I)
_RECIEN = re.compile(r"reci[eé]n\s+diagnosticad[oa]|debut\s+reciente|diagn[oó]stico\s+reciente|diagnosticad[oa]\s+recientemente", re.I)
_CTRL = re.compile(r"control|hba1c|a1c|laborator|examen|consulta", re.I)


def _dx(t):
    m2, m1 = _DM2.search(t), _DM1.search(t)
    if m1 and not m2:
        return Hallazgo(NO_CUMPLE, _cita(t, m1.start(), m1.end()), "diabetes tipo 1")
    if m1 and m2:
        return Hallazgo(SIN_INFO, None, "menciona tipo 1 y tipo 2")
    if not m2:
        return Hallazgo(SIN_INFO, None, "sin mención de diabetes tipo 2")
    for a, b in _oraciones(t):
        s = t[a:b]
        if not _DX_KW.search(s):
            continue
        m = _RECIEN.search(s)
        if m:
            return Hallazgo(NO_CUMPLE, _cita(t, a + m.start(), a + m.end()), "diagnóstico reciente")
        m = _HACE.search(s)
        if m:
            n = _num(m.group(1))
            anios = n if m.group(2).lower().startswith("año") else n / 12
            return Hallazgo(CUMPLE if anios >= 1 else NO_CUMPLE, _cita(t, a + m.start(), a + m.end()), f"{anios:.1f} años")
        m = _EVOL.search(s)
        if m:
            anios = _num(m.group(1) or m.group(2))
            return Hallazgo(CUMPLE if anios >= 1 else NO_CUMPLE, _cita(t, a + m.start(), a + m.end()), f"{anios:.0f} años")
        m = _MES_ANIO.search(s)
        if m and not re.search(r"hba1c|a1c|laborator|examen", s, re.I):
            meses = (REF[0] - int(m.group(2))) * 12 + (REF[1] - MESES[m.group(1).lower()])
            return Hallazgo(CUMPLE if meses >= 12 else NO_CUMPLE, _cita(t, a + m.start(), a + m.end()), f"{meses} meses")
        m = _ANIO.search(s)
        if m and not _CTRL.search(s):
            d = REF_ANIO - int(m.group(1))
            q = _cita(t, a + m.start(), a + m.end())
            if d >= 2:
                return Hallazgo(CUMPLE, q, f"diagnóstico {m.group(1)}")
            if d == 0:
                return Hallazgo(NO_CUMPLE, q, "diagnóstico este año")
            return Hallazgo(SIN_INFO, None, "solo el año: no se puede asegurar >= 1 año")
    return Hallazgo(SIN_INFO, None, "duración del diagnóstico no indicada")


# ---------- I3: HbA1c 7,5 - 10 % ----------
_HBA = re.compile(r"(?:hb\s?a1c|\ba1c|hemoglobina\s+glic[oa]silada|hemoglobina\s+glicada)(?:\s*\([^)]{0,20}\))?"
                  r"[^\d\n.;]{0,25}?(\d{1,3}(?:[.,]\d{1,2})?)(\s*%|\s*por\s+ciento|\s*mmol)?", re.I)


def _hba1c(t):
    ms = list(_HBA.finditer(t))
    if not ms:
        return Hallazgo(SIN_INFO, None, "HbA1c no registrada")
    m = ms[-1]
    v = float(m.group(1).replace(",", "."))
    if (m.group(2) or "").strip().startswith("mmol") or not 3 <= v <= 20:
        return Hallazgo(SIN_INFO, None, "valor o unidad de HbA1c dudosos")
    return Hallazgo(CUMPLE if 7.5 <= v <= 10 else NO_CUMPLE, _ex(t, m.start(), m.end()), f"{v} %")


# ---------- E1: embarazo ----------
_PREG = re.compile(r"\bembaraz\w*|\bgestante\b|\bgestaci[oó]n\b|\bgestando\b", re.I)
_PREG_OTRO = re.compile(r"\b(?:previos?|anteriores?|G\d|P\d|gestas?|hij[oa]s?|planea\w*|planific\w*|desea|busca)\b", re.I)
_PREG_ACT = re.compile(r"\b(?:cursa|actual\w*|semanas|FUM|embarazada\s+de)\b", re.I)
_SEXO_M = re.compile(r"\b(?:var[oó]n|hombre|masculino)\b", re.I)
_MENOP = re.compile(r"\b(?:menopausi\w*|menop[aá]usic[ao]|postmenop\w+|histerectom[ií]a)\b", re.I)


_APL = re.compile(r"\bPaciente\s+(?:hombre|mujer)\s+de\s+\d{1,3}\s+años", re.I)


def _embarazo(t, sexo=None, edad=None):
    """Regla del estudio: si la persona es hombre o tiene más de 50 años, el criterio NO APLICA.
    `sexo`: código N231 (1 hombre, 2 mujer) si viene como metadato; si no, se lee del texto."""
    masc = sexo == 1 or (sexo is None and bool(_SEXO_M.search(t)))
    if masc or (edad is not None and edad.valor is not None and edad.valor > 50):
        m = _APL.search(t) or (_SEXO_M.search(t) if masc else None)
        if m:
            return Hallazgo(NO_APLICA, _ex(t, m.start(), m.end()), "hombre" if masc else "mayor de 50 años")
        if edad is not None and edad.cita and not masc:
            return Hallazgo(NO_APLICA, edad.cita, "mayor de 50 años")
        return Hallazgo(NO_APLICA, None, "metadato: sexo biológico codificado (N231: 1 = Hombre)")
    ev = []
    for m in _PREG.finditer(t):
        sa, sb = _oracion_de(t, m.start())
        if _PREG_OTRO.search(t[sa:sb]) and not _PREG_ACT.search(t[sa:sb]):
            continue
        r = _clasificar(t, m.start(), m.end(), historico=False)
        if r:
            ev.append(r)
    return _combinar(ev, "sin información sobre embarazo")


# ---------- E2: insuficiencia renal grave (VFG < 30, ERC 4-5, diálisis) ----------
_R_GRAVE = [re.compile(p, re.I) for p in (
    r"insuficiencia\s+renal\s+(?:cr[oó]nica\s+)?(?:grave|severa|terminal|avanzada)",
    r"\bERC\s*(?:etapa|estadio|G)?\s*[45]\b",
    r"enfermedad\s+renal\s+cr[oó]nica\s+(?:etapa|estadio)\s*[45]",
    r"\bhemodi[aá]lisis\b|\bdi[aá]lisis\b", r"\b(?:IRCT|ERCT)\b", r"\bIRC\s+(?:grave|terminal)\b")]
_R_NO = [re.compile(p, re.I) for p in (
    r"funci[oó]n\s+renal\s+(?:normal|conservada)",
    r"\bsin\s+(?:insuficiencia\s+renal|nefropat[ií]a|enfermedad\s+renal|ERC|IRC|compromiso\s+renal)",
    r"\bniega\s+(?:insuficiencia\s+renal|nefropat[ií]a)",
    r"\bno\s+(?:tiene|presenta|refiere)\s+(?:insuficiencia\s+renal|nefropat[ií]a)",
    r"\bERC\s*(?:etapa|estadio|G)?\s*[123]\b", r"insuficiencia\s+renal\s+(?:leve|moderada)")]
_R_VFG = re.compile(r"(?:\bVFG|\bTFG|eGFR|filtrado\s+glomerular|\bClCr\b)\D{0,20}?(\d{1,3}(?:[.,]\d+)?)", re.I)
_R_GEN = re.compile(r"insuficiencia\s+renal|nefropat[ií]a|\bERC\b|\bIRC\b|enfermedad\s+renal", re.I)


def _renal(t):
    ev, spans = [], []
    for rx in _R_GRAVE:
        for m in rx.finditer(t):
            spans.append((m.start(), m.end()))
            r = _clasificar(t, m.start(), m.end(), familia=True)
            if r:
                ev.append(r)
    for rx in _R_NO:
        for m in rx.finditer(t):
            spans.append((m.start(), m.end()))
            ev.append(("n", _ex(t, m.start(), m.end())))
    ms = list(_R_VFG.finditer(t))
    if ms:
        m = ms[-1]
        spans.append((m.start(), m.end()))
        ev.append(("c" if float(m.group(1).replace(",", ".")) < 30 else "n", _ex(t, m.start(), m.end())))
    for m in _R_GEN.finditer(t):
        if any(a <= m.start() < b for a, b in spans):
            continue
        r = _clasificar(t, m.start(), m.end(), familia=True)
        if r:
            ev.append(r if r[0] == "n" else ("a", None))
    return _combinar(ev, "sin datos de función renal")


# ---------- E3: uso de insulina ----------
_INS = re.compile(r"\b(?:insulin\w*|NPH|glargina|lispro|aspart|detemir|degludec|glulisina|Lantus|Levemir|Tresiba|"
                  r"NovoRapid|Humalog|Toujeo)\b", re.I)
_INS_LISTA = re.compile(r"(?:tratamiento|medicaci[oó]n|medicamentos|f[aá]rmacos)(?:\s+actual(?:es)?)?\s*:\s*[^.\n;]+", re.I)


def _insulina(t):
    ev = []
    for m in _INS.finditer(t):
        if m.group().lower().startswith("insulinorresist") or re.search(r"resistencia\s+(?:a|de)\s+la\s+$", t[max(0, m.start() - 20):m.start()], re.I):
            continue
        r = _clasificar(t, m.start(), m.end(), familia=True)
        if r:
            ev.append(r)
    if not ev:
        m = _INS_LISTA.search(t)
        if m and not _INS.search(m.group(0)):
            return Hallazgo(NO_CUMPLE, m.group(0).strip(), "lista de medicación sin insulina")
    return _combinar(ev, "sin información sobre insulina")


# ---------- E4: otro estudio en los últimos 6 meses ----------
_STU = re.compile(r"(?:participaci[oó]n|participa\w*|particip[oó]|inclusi[oó]n)(?:\s+actualmente)?\s+en\s+(?:otros\s+|alg[uú]n\s+|un\s+|el\s+)?"
                  r"(?:estudios?|ensayos?|protocolos?)(?:\s+cl[ií]nic\w+)?"
                  r"|\bensayos?(?:\s+cl[ií]nicos?)?\b|\bestudios?\s+cl[ií]nic\w+"
                  r"|\bprotocolos?\s+(?:de\s+investigaci[oó]n|cl[ií]nic\w+)|\botros\s+estudios\b"
                  r"|\bestudios?\s+de\s+investigaci[oó]n\b|\binvestigaci[oó]n\s+cl[ií]nica\b", re.I)
_TERMINO = re.compile(r"termin[oó]\s+en\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\s+de\s+((?:19|20)\d{2})", re.I)
_HACE_T = re.compile(rf"\bhace\s+{_PNUM}\s+(meses|mes|semanas?|años?)\b", re.I)


def _estudio(t):
    ev = []
    for m in _STU.finditer(t):
        a, b = m.start(), m.end()
        r = _clasificar(t, a, b, familia=True, historico=False)
        if r is None:
            continue
        if r[0] != "c":
            ev.append(r)
            continue
        sa, sb = _oracion_de(t, a)
        sent = t[sa:sb]
        fm = _TERMINO.search(sent)
        tm = _HACE_T.search(sent)
        if fm:
            meses = (REF[0] - int(fm.group(2))) * 12 + (REF[1] - MESES[fm.group(1).lower()])
            ev.append(("c" if meses <= 6 else "n", _cita(t, a, max(b, sa + fm.end()))))
        elif tm:
            n, u = _num(tm.group(1)), tm.group(2).lower()
            meses = n if u.startswith("mes") else (n * 0.23 if u.startswith("semana") else n * 12)
            ev.append(("c" if meses <= 6 else "n", _cita(t, a, max(b, sa + tm.end()))))
        elif re.search(r"\b(?:actualmente|en curso|participa)\b", sent, re.I):
            ev.append(("c", r[1]))
        else:
            ev.append(("a", None))
    return _combinar(ev, "sin información sobre otros estudios")


def extraer(texto, sexo=None):
    edad = _edad(texto)
    return {"I1": edad, "I2": _dx(texto), "I3": _hba1c(texto),
            "E1": _embarazo(texto, sexo, edad), "E2": _renal(texto), "E3": _insulina(texto), "E4": _estudio(texto)}


def codificar_cie10(texto):
    """Codificación CIE-10 del diagnóstico: diabetes tipo 2 -> E11 (tipo 1 -> E10)."""
    m2, m1 = _DM2.search(texto), _DM1.search(texto)
    if m2 and not m1:
        return "E11"
    if m1 and not m2:
        return "E10"
    return None
