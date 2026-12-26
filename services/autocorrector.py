"""Capa de autocorrección sobre enviar_nube.traducir_en.

Cada frase pasa por: reglas de base + reglas aprendidas -> motor de siempre ->
revisor. Si el revisor encuentra algo, se pide a Gemini una corrección, que solo
se usa y se memoriza si supera las mismas comprobaciones. Si no hay clave de
API, o la corrección no convence, se deja la traducción del motor y la frase
queda anotada como pendiente."""
import json
import os
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from services import revisor

AQUI = os.path.dirname(os.path.abspath(__file__))
PALMA = ZoneInfo("Europe/Madrid")
FICHERO_APRENDIDO = os.path.join(AQUI, "aprendido.json")

_D = r"(?:NORTE|SUR|ESTE|OESTE|NORESTE|NORDESTE|NOROESTE|SURESTE|SUDESTE|SUROESTE|SUDOESTE)"
_R = r"(?:COMPONENTE )?(?:NNE|NNW|ENE|ESE|SSE|SSW|WSW|WNW|NE|NW|SE|SW|N|S|E|W)\b"
_DIR_EN = {"NORTE": "NORTH", "SUR": "SOUTH", "ESTE": "EAST", "OESTE": "WEST", "NORESTE": "NE", "NORDESTE": "NE",
           "NOROESTE": "NW", "SURESTE": "SE", "SUDESTE": "SE", "SUROESTE": "SW", "SUDOESTE": "SW"}

# Español -> español que el motor ya sabe traducir.
_NORMALIZAR = [
    (r"\b7 U 8\b", "7 O 8"),
    (r"\bENTORNO A\b", "EN TORNO A"),
    (rf"\bMOVI[EÉ]NDOSE AL (?={_D}\b(?! HACIA))", "DESPLAZÁNDOSE AL "),
    (rf"\bROLANDO EN TODA EL [AÁ]REA A ({_R}(?: [OY] {_R})?)", r"ROLANDO A \1 EN TODA LA ZONA"),
    (r"\bEN TODA EL [AÁ]REA\b", "EN TODA LA ZONA"),
    (r"\bDESDE POR LA (?=MAÑANA|TARDE|NOCHE)", "DESDE LA "),
    (r"\bDISMINUYENDO HASTA (?=RIZADA)", "DISMINUYENDO A "),
    (r"\bA FINAL(?=[.,;]|$)", "AL FINAL"),
    (r"\bPOR A (?=MAÑANA|TARDE|NOCHE)", "POR LA "),
    # «TENDIENDO DE MADRUGADA A W 2 O 3»: el momento va detrás (BECOMING W 2 OR 3 IN THE EARLY MORNING).
    (rf"\bTENDIENDO (PRONTO|(?:DE|DESDE LA|POR LA|DURANTE LA|AL|A|DESDE EL|DESDE) (?:MADRUGADA|MAÑANA|TARDE|NOCHE|ATARDECER|AMANECER|"
     rf"ANOCHECER|MEDIOD[IÍ]A|MEDIANOCHE|FINAL)) A ((?:(?:COMPONENTE )?{_R}(?: [OY] {_R})*|VARIABLE)(?: \d(?: [AO] \d)?)?)(?=[.,;]| [YE] |$)",
     r"TENDIENDO A \2 \1"),
    (r"\bCHUBASCOS (?=DISPERSOS|AISLADOS)", "AGUACEROS "),
    (r"\bCENTROEUROPA\b", "EL CENTRO DE EUROPA"),
]


def _costas(m):
    dirs = re.findall(rf"\b{_D}\b", m.group(1))
    en = [_DIR_EN[d] for d in dirs]
    lista = en[0] if len(en) == 1 else ", ".join(en[:-1]) + " & " + en[-1]
    return f"ON THE {lista} COAST" + ("S" if len(en) > 1 else "")


# Español -> inglés definitivo.
_REGLAS_BASE = [
    (rf"\bEN COSTAS? ({_D}(?:(?:, | Y ){_D})*)\b(?! DE)", _costas),
    (r"\bEN COSTA E\b", lambda m: "ON THE EAST COAST"),
    (r"\bEN COSTA(?=[.,;]|$)", lambda m: "ON THE COAST"),
    (r"(?<!EXTENDIÉNDOSE A )\bEUROPA OCCIDENTAL\b(?! EXTENDI)", lambda m: "WESTERN EUROPE"),
    (r"\bA SOTAVENTO DEL ESTRECHO\b", lambda m: "IN THE LEE OF THE STRAIT"),
    (r"\bEN CANAL ENTRE ISLAS\b", lambda m: "IN THE CHANNEL BETWEEN ISLANDS"),
    (r"\bEN AGUAS COSTERAS DEL (NORTE|SUR) DE GIRONA\b",
     lambda m: f"IN COASTAL WATERS OF {_DIR_EN[m.group(1)]}ERN GIRONA"),
    (r"^COSTAS DE(?= [^\W\d_]+:)", lambda m: "COASTS OF"),
    (r"\bEL MEDITERR[AÁ]NEO(?=[.,;]| Y |$)", lambda m: "THE MEDITERRANEAN"),
    (r"\bEN TORNO AL DELTA DEL EBRO\b", lambda m: "AROUND THE EBRO DELTA"),
    (r"\bEN EL DELTA DEL EBRO\b", lambda m: "IN THE EBRO DELTA"),
    (r"(?<=\bDEL )DELTA DEL EBRO\b", lambda m: "THE EBRO DELTA"),
    (r"(?<!\bEL )(?<!\bAL )\bDELTA DEL EBRO\b", lambda m: "EBRO DELTA"),
    (r"(?<!CON )\bBRISAS\b", lambda m: "SEA BREEZES"),
    (r"\bDESDE LA PENÍNSULA IBÉRICA HASTA\b", lambda m: "FROM THE IBERIAN PENINSULA TO"),
    (r"\bEN GENERAL\b", lambda m: "GENERALLY"),
]


def limpiar(t):
    return re.sub(r"\s+", " ", (t or "").upper()).strip()


def memoria_vacia():
    return {"reglas": {}, "frases": {}, "toponimos": [], "pendientes": {}}


def leer_memoria(ruta=FICHERO_APRENDIDO):
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        return {**memoria_vacia(), **datos}
    except FileNotFoundError:
        return memoria_vacia()


def escribir_memoria(datos, ruta=FICHERO_APRENDIDO):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def fusionar(remota, nuevo):
    """Añade lo aprendido hoy. Lo que ya estaba (o se corrigió a mano) manda."""
    m = {**memoria_vacia(), **remota}
    m["reglas"] = {**nuevo["reglas"], **m["reglas"]}
    m["frases"] = {**nuevo["frases"], **m["frases"]}
    m["toponimos"] = sorted(set(m["toponimos"]) | set(nuevo["toponimos"]))
    m["pendientes"] = {k: v for k, v in {**m["pendientes"], **nuevo["pendientes"]}.items() if k not in nuevo["resueltas"]}
    return m


class Autocorrector:
    def __init__(self, motor, memoria=None, reparador=None, corpus=(), segundos=180):
        self.motor = motor
        self.memoria = memoria or memoria_vacia()
        self.reparador = reparador          # función (es, en, problemas, intento_previo) -> dict
        self.corpus = list(corpus)          # frases conocidas que ninguna regla nueva puede cambiar
        self.nuevo = {**memoria_vacia(), "resueltas": []}
        self.informe = []                   # lo que se contará por correo
        self.cache = {}
        self.historial = {}                 # frase -> pasos con su hora, para contarlos por correo
        self.dar_plazo(segundos)

    def dar_plazo(self, segundos):
        """Tiempo máximo para consultar a la IA: el boletín nunca debe esperar."""
        self.limite = time.monotonic() + segundos

    # --- traducción -------------------------------------------------------
    def _traducir(self, es, reglas):
        t = limpiar(es)
        piezas = []

        def guardar(texto):
            piezas.append(texto)
            return f"__APR{len(piezas) - 1}__"

        for k in sorted(reglas, key=len, reverse=True):
            t = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", lambda m, k=k: guardar(reglas[k]), t)
        for pat, rep in _NORMALIZAR:
            t = re.sub(pat, rep, t)
        for pat, rep in _REGLAS_BASE:
            t = re.sub(pat, lambda m, rep=rep: guardar(rep(m)), t)
        en = self.motor(t)
        for i, texto in enumerate(piezas):
            en = en.replace(f"__APR{i}__", texto)
        return en

    def problemas(self, es, en, extra=()):
        return revisor.revisar(es, en, set(self.memoria["toponimos"]) | set(extra))

    def traducir(self, texto):
        es = limpiar(texto)
        if not es:
            return ""
        if es not in self.cache:
            try:
                self.cache[es] = self._resolver(es)
            except Exception as e:  # la autocorrección nunca puede tumbar el boletín
                print(f"Autocorrector: {type(e).__name__}: {e}")
                self.cache[es] = self.motor(texto)
        return self.cache[es]

    def _resolver(self, es):
        if es in self.memoria["frases"]:
            self._cerrar_pendiente(es, self.memoria["frases"][es])
            return self.memoria["frases"][es]
        en = self._traducir(es, self.memoria["reglas"])
        problemas = self.problemas(es, en)
        if problemas:
            if es not in self.memoria["pendientes"]:
                self._paso(es, f"Duda detectada: {'; '.join(problemas)}")
            corregida = self._reparar(es, en, problemas)
            if corregida:
                return corregida
            self._anotar_pendiente(es, en, problemas)
        else:
            self._cerrar_pendiente(es, en)
        return en

    def _paso(self, es, texto):
        pasos = self.historial.setdefault(es, list(self.memoria["pendientes"].get(es, {}).get("historial", [])))
        pasos.append(f"{datetime.now(PALMA):%d/%m %H:%M}  {texto}")
        del pasos[1:-12]                    # el principio y lo más reciente
        return pasos

    def _cerrar_pendiente(self, es, en):
        """Una frase de la que ya se avisó ha quedado bien: hay que contarlo."""
        aviso = self.memoria["pendientes"].get(es)
        if aviso is not None:
            self.nuevo["resueltas"].append(es)
            self.informe.append({"tipo": "resuelta", "es": es, "antes": aviso.get("en", ""), "en": en,
                                 "problemas": aviso.get("problemas", []),
                                 "historial": self._paso(es, f"Resuelto: {en}")})

    def _anotar_pendiente(self, es, en, problemas):
        pasos = self._paso(es, "Sin resolver: se reintentará en el próximo boletín o repaso")
        if es not in self.memoria["pendientes"]:
            self.informe.append({"tipo": "pendiente", "es": es, "en": en, "problemas": problemas, "historial": pasos})
        self.nuevo["pendientes"][es] = {"en": en, "problemas": problemas, "historial": pasos}

    # --- aprendizaje ------------------------------------------------------
    def _reparar(self, es, en, problemas):
        previo = None
        for _ in range(2):
            if self.reparador is None or time.monotonic() > self.limite:
                return None
            prop = self.reparador(es, en, problemas, previo)
            if not prop:
                self._paso(es, "Gemini no ha dado una respuesta válida")
                return None
            nombres = [n for n in map(limpiar, prop.get("toponimos", [])) if self._nombre_valido(n, es)]
            final = limpiar(prop.get("traduccion"))
            fallos = self._fallos_frase(es, final, nombres)

            # Lo ideal es una regla corta que sirva para otros boletines.
            reglas = {}
            for r in prop.get("reglas", []):
                k, v = limpiar(r.get("es")), limpiar(r.get("en"))
                if self._regla_valida(k, v, es, nombres):
                    reglas[k] = v
            if reglas or nombres:
                con_reglas = self._traducir(es, {**self.memoria["reglas"], **reglas})
                # Una regla debe reproducir la frase completa propuesta; si no, encaja mal en el hueco.
                encaja = not reglas or con_reglas.rstrip(".") == final.rstrip(".")
                if encaja and not self.problemas(es, con_reglas, nombres) and self._no_rompe_nada(reglas):
                    self._memorizar(es, en, con_reglas, problemas, reglas, nombres)
                    return con_reglas
            if not fallos:
                self._memorizar(es, en, final, problemas, {}, nombres, frase=True)
                return final
            previo = {"traduccion": final, "fallos": fallos}
            self._paso(es, f"Gemini propone: {final or '(nada)'}. Rechazado: {'; '.join(fallos)}")
            print(f"Autocorrector: propuesta rechazada: {final} -> {'; '.join(fallos)}")
        return None

    def _fallos_frase(self, es, en, nombres):
        fallos = self.problemas(es, en, nombres)
        if re.search(r"[^\w\s.,;:'&()/+-]", en):
            fallos.append("contiene caracteres no permitidos")
        # Veering/backing lo calcula solo el motor; una IA debe usar el término neutro.
        if re.search(r"\b(?:VEERING|BACKING)\b", en) or len(re.findall(r"\bROLANDO\b", es)) != len(re.findall(r"\bSHIFTING\b", en)):
            fallos.append("«ROLANDO» debe traducirse como SHIFTING")
        return fallos

    def _nombre_valido(self, n, es):
        return (bool(re.fullmatch(r"[^\W\d_]{3,}(?:[ '-][^\W\d_]+){0,5}", n))
                and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", es) is not None
                and not set(re.findall(r"\w+", n)) & revisor.NO_TOPONIMO)

    def _regla_valida(self, k, v, es, nombres):
        return (len(k) >= 5 and bool(v) and k != v and "ROLANDO" not in k
                and not re.search(r"\d", k + v)
                and re.fullmatch(r"[\w\s.,;:'&()/+-]+", v) is not None
                and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", es) is not None
                and not self.problemas(k, v, nombres))

    def _no_rompe_nada(self, reglas):
        """Ninguna frase conocida que ya salía bien puede cambiar."""
        juntas = {**self.memoria["reglas"], **reglas}
        for frase in self.corpus:
            f = limpiar(frase)
            if any(k in f for k in reglas):
                antes = self._traducir(f, self.memoria["reglas"])
                if not self.problemas(f, antes) and self._traducir(f, juntas) != antes:
                    return False
        return True

    def _memorizar(self, es, antes, ahora, problemas, reglas, nombres, frase=False):
        for destino in (self.memoria, self.nuevo):
            destino["reglas"].update(reglas)
            destino["toponimos"] = sorted(set(destino["toponimos"]) | set(nombres))
            # Los avisos llevan fecha y hora: no se repiten, no vale la pena guardarlos.
            if frase and "HORAS UTC" not in es:
                destino["frases"][es] = ahora
        if es in self.memoria["pendientes"]:
            self._cerrar_pendiente(es, ahora)
            self.informe[-1]["reglas"] = reglas
            return
        self.nuevo["resueltas"].append(es)
        self.informe.append({"tipo": "corregida", "es": es, "antes": antes, "en": ahora, "problemas": problemas,
                             "reglas": reglas, "historial": self._paso(es, f"Resuelto: {ahora}")})
