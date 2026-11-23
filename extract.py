
import argparse
import csv
import json
import re
import statistics
import unicodedata
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
CARPETA_DEFECTO = BASE / "materials_co2"
SALIDA_DEFECTO = BASE / "resultados"

CRITERIOS = {
    "sensitivity": [
        "sensitivity", "sensitivities", "sensibilidad",
        "sensing response", "response magnitude", "sensor response",
    ],
    "lod": [
        "limit of detection", "detection limit", "lod",
        "lowest detectable concentration", "limite de deteccion",
    ],
    "response_time": [
        "response time", "t90", "rise time", "tiempo de respuesta",
    ],
    "recovery_time": [
        "recovery time", "recovery", "decay time", "tiempo de recuperacion",
    ],
    "operational_stability": [
        "operational stability", "long term stability", "stability",
        "reproducibility", "repeatability", "cycling", "cycles", "cycle",
        "estabilidad", "ciclos",
    ],
}

UNIDADES = {
    "ppm": ("ppm", 1.0), "ppb": ("ppm", 1e-3), "ppt": ("ppm", 1e-6),
    "ms": ("s", 1e-3),
    "s": ("s", 1.0), "sec": ("s", 1.0), "secs": ("s", 1.0), "seg": ("s", 1.0),
    "second": ("s", 1.0), "seconds": ("s", 1.0),
    "segundo": ("s", 1.0), "segundos": ("s", 1.0),
    "min": ("s", 60.0), "mins": ("s", 60.0),
    "minute": ("s", 60.0), "minutes": ("s", 60.0),
    "minuto": ("s", 60.0), "minutos": ("s", 60.0),
    "cycle": ("cycles", 1.0), "cycles": ("cycles", 1.0),
    "ciclo": ("cycles", 1.0), "ciclos": ("cycles", 1.0),
    "%": ("%", 1.0),
    "hz": ("Hz", 1.0), "khz": ("kHz", 1.0), "mhz": ("MHz", 1.0),
    "mv": ("mV", 1.0), "v": ("V", 1.0),
    "ma": ("mA", 1.0), "ua": ("uA", 1.0), "na": ("nA", 1.0),
    "ohm": ("ohm", 1.0), "kohm": ("kohm", 1.0),
    "db": ("dB", 1.0), "nm": ("nm", 1.0), "pf": ("pF", 1.0),
}

_TIEMPO = {"ms", "s", "sec", "secs", "seg", "second", "seconds", "segundo", "segundos",
           "min", "mins", "minute", "minutes", "minuto", "minutos"}

UNIDADES_POR_CRITERIO = {
    "sensitivity": {"%", "hz", "khz", "mhz", "mv", "v", "ma", "ua", "na",
                    "ohm", "kohm", "db", "nm", "pf"},
    "lod": {"ppm", "ppb", "ppt"},
    "response_time": _TIEMPO,
    "recovery_time": _TIEMPO,
    "operational_stability": {"cycle", "cycles", "ciclo", "ciclos"},
}


ELEMENTOS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
    "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce "
    "Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn "
    "Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl "
    "Mc Lv Ts Og"
).split()
SET_ELEMENTOS = set(ELEMENTOS)

EXCLUIDOS = {
    "NO", "NO2", "N2O", "NH3", "H2S", "CO", "CO2", "SO2", "O3", "H2O", "H2O2", "CH4",
    "HCHO", "HCN", "HCl", "PH3", "AsH3", "Cl2", "C2H5OH", "CH3OH", "C3H6O", "C6H6",
    "NaOH", "KOH", "NH4OH", "HNO3", "H2SO4", "H3PO4", "NaCl", "KCl",
}

METALES_SUELTOS = {"Au", "Ag", "Pt", "Pd", "Cu", "Ni", "Zn", "Fe", "Ti", "Sn", "Ru",
                   "Rh", "Ir", "Bi", "Sb", "Si", "Ge", "Mo"}


PERMITIDOS_MAYUS = {"BN"}

NOMBRES_MATERIALES = {
    "graphene": ("graphene", "C"),
    "graphene oxide": ("graphene oxide", "CO"),
    "reduced graphene oxide": ("rGO", "CO"),
    "rgo": ("rGO", "CO"),
    "carbon nanotube": ("CNT", "C"),
    "carbon nanotubes": ("CNT", "C"),
    "cnt": ("CNT", "C"), "cnts": ("CNT", "C"),
    "mwcnt": ("CNT", "C"), "mwcnts": ("CNT", "C"),
    "swcnt": ("CNT", "C"), "swcnts": ("CNT", "C"),
    "zinc oxide": ("ZnO", "ZnO"),
    "tin oxide": ("SnO2", "SnO2"),
    "titanium dioxide": ("TiO2", "TiO2"),
    "tungsten oxide": ("WO3", "WO3"),
    "indium oxide": ("In2O3", "In2O3"),
    "polyaniline": ("polyaniline", "C6H5N"), "pani": ("polyaniline", "C6H5N"),
    "polypyrrole": ("polypyrrole", "C4H5N"), "ppy": ("polypyrrole", "C4H5N"),
}

PATRON_TOKEN = re.compile(r"\d+(?:\.\d+)?|%|[A-Za-z][A-Za-z0-9]*")
PATRON_NUMERO = re.compile(r"\d+(?:\.\d+)?")


def parsear_formula(tok: str):
    elems, i, n = [], 0, len(tok)
    while i < n:
        if not ("A" <= tok[i] <= "Z"):
            return None
        if i + 1 < n and "a" <= tok[i + 1] <= "z" and tok[i:i + 2] in SET_ELEMENTOS:
            simbolo = tok[i:i + 2]
        elif tok[i] in SET_ELEMENTOS:
            simbolo = tok[i]
        else:
            return None
        elems.append(simbolo)
        i += len(simbolo)
        while i < n and tok[i].isdigit():
            i += 1
    return elems or None


def elementos_de_token(tok: str):
    if tok in EXCLUIDOS:
        return None
    elems = parsear_formula(tok)
    if not elems:
        return None
    if len(elems) == 1:
        return elems if tok in METALES_SUELTOS else None
    if tok.isupper() and not any(c.isdigit() for c in tok) and tok not in PERMITIDOS_MAYUS:
        return None
    return sorted(set(elems), key=ELEMENTOS.index)


_NOMBRES = {}
for _nombre, (_etq, _formula) in NOMBRES_MATERIALES.items():
    _NOMBRES[tuple(_nombre.split())] = (_etq, parsear_formula(_formula))
_NOMBRE_MAX = max(len(k) for k in _NOMBRES)


def detectar_materiales(tokens_cs: list[str], tokens: list[str]):
    menciones, i, n = [], 0, len(tokens)
    while i < n:
        for largo in range(_NOMBRE_MAX, 0, -1):
            clave = tuple(tokens[i:i + largo])
            if len(clave) == largo and clave in _NOMBRES:
                etq, elems = _NOMBRES[clave]
                menciones.append((i, i + largo, etq, elems))
                i += largo
                break
        else:
            elems = elementos_de_token(tokens_cs[i])
            if elems:
                menciones.append((i, i + 1, tokens_cs[i], elems))
            i += 1
    return menciones



def leer_txt(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ruta.read_text(encoding="latin-1")


def normalizar(texto: str, minusculas: bool = True) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    if minusculas:
        texto = texto.lower()
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto)
    texto = re.sub(r"[-_\u2010-\u2015]", " ", texto)
    texto = re.sub(r"(?<=\d),(?=\d)", ".", texto)
    return re.sub(r"\s+", " ", texto).strip()


def tokenizar(texto_normalizado: str) -> list[str]:
    return PATRON_TOKEN.findall(texto_normalizado)


def extraer_valores(tokens: list[str]):
    valores = []
    for k, tok in enumerate(tokens):
        if tok not in UNIDADES or k == 0 or not PATRON_NUMERO.fullmatch(tokens[k - 1]):
            continue
        inicio = k - 1
        if inicio >= 1 and PATRON_NUMERO.fullmatch(tokens[inicio - 1]):
            inicio -= 1  # rango tipo "10 30 s"
        unidad_std, factor = UNIDADES[tok]
        valores.append({
            "inicio": inicio,
            "fin": k,
            "unidad_token": tok,
            "unidad_estandar": unidad_std,
            "valores_estandar": [round(float(n) * factor, 6) for n in tokens[inicio:k]],
            "valor_texto": " ".join(tokens[inicio:k + 1]),
        })
    return valores


def preparar_keywords():
    indice = defaultdict(list)
    for criterio, frases in CRITERIOS.items():
        for frase in frases:
            toks = tuple(tokenizar(normalizar(frase)))
            if toks:
                indice[toks[0]].append((criterio, frase, toks))
    for lista in indice.values():
        lista.sort(key=lambda x: len(x[2]), reverse=True)
    return indice


def _distancia(ini_kw, fin_kw, val):
    if val["inicio"] >= fin_kw:
        return val["inicio"] - fin_kw
    if val["fin"] < ini_kw:
        return ini_kw - val["fin"]
    return 0


def buscar(tokens, indice, valores, ventana: int, contexto: int):
    mejores = {}
    descartados = defaultdict(int)

    for i, tok in enumerate(tokens):
        for criterio, frase, toks in indice.get(tok, []):
            if tuple(tokens[i:i + len(toks)]) != toks:
                continue
            j = i + len(toks)
            validas = UNIDADES_POR_CRITERIO[criterio]

            candidatos = []
            for v in valores:
                if v["unidad_token"] not in validas:
                    continue
                d = _distancia(i, j, v)
                if d <= ventana:
                    candidatos.append((d, 0 if v["inicio"] >= j else 1, v))

            if not candidatos:
                descartados[criterio] += 1
            else:
                d, _, v = min(candidatos, key=lambda x: (x[0], x[1]))
                ini_ctx = max(0, min(i, v["inicio"]) - contexto)
                fin_ctx = min(len(tokens), max(j, v["fin"] + 1) + contexto)
                hallazgo = {
                    "criterio": criterio,
                    "keyword": frase,
                    "posicion_token": i,
                    "span_ini": min(i, v["inicio"]),
                    "span_fin": max(j, v["fin"] + 1),
                    "valor_texto": v["valor_texto"],
                    "valores_estandar": v["valores_estandar"],
                    "unidad_estandar": v["unidad_estandar"],
                    "distancia_tokens": d,
                    "contexto": " ".join(tokens[ini_ctx:fin_ctx]),
                }
                clave = (criterio, v["inicio"])
                if clave not in mejores or d < mejores[clave]["distancia_tokens"]:
                    mejores[clave] = hallazgo
            break

    hallazgos = sorted(mejores.values(), key=lambda h: h["posicion_token"])
    return hallazgos, dict(descartados)



def _dist_mencion(span_ini, span_fin, m_ini, m_fin):
    if m_fin <= span_ini:
        return span_ini - m_fin
    if m_ini >= span_fin:
        return m_ini - span_fin
    return 0


AGREGACIONES = {
    "mean": statistics.mean, "median": statistics.median,
    "min": min, "max": max, "first": lambda v: v[0],
}


def agregar(lecturas, modo: str):
    """lecturas: [(valor, unidad)]. Usa solo la unidad mas frecuente y agrega sus valores."""
    if not lecturas:
        return ""
    por_unidad = defaultdict(list)
    for valor, unidad in lecturas:
        por_unidad[unidad].append(valor)
    valores = max(por_unidad.values(), key=len)  # empate -> la primera unidad vista
    return round(float(AGREGACIONES[modo](valores)), 6)


def construir_matriz(menciones, hallazgos, oracion, ventana_material: int,
                     solo_con_lecturas: bool, agregacion: str):
    filas = {}
    for _, _, etq, elems in menciones:
        f = filas.setdefault(etq, {"elementos": set(), "lecturas": defaultdict(list)})
        f["elementos"].update(elems)

    for h in hallazgos:
        mejor = None
        for m_ini, m_fin, etq, _ in menciones:
            d = _dist_mencion(h["span_ini"], h["span_fin"], m_ini, m_fin)
            if d <= ventana_material:
                despues = m_ini > h["span_ini"]
                if oracion[m_ini] == oracion[h["span_ini"]]:
                    clave = (0, d, despues)
                else:
                    clave = (1, despues, d)
                if mejor is None or clave < mejor[0]:
                    mejor = (clave, etq)
        if mejor:
            valor = statistics.mean(h["valores_estandar"])
            filas[mejor[1]]["lecturas"][h["criterio"]].append((valor, h["unidad_estandar"]))
            h["material"] = mejor[1]
        else:
            h["material"] = None
    matriz = []
    for etq, f in filas.items():
        if solo_con_lecturas and not f["lecturas"]:
            continue
        matriz.append([
            etq,
            *[1 if e in f["elementos"] else 0 for e in ELEMENTOS],
            *[agregar(f["lecturas"].get(c, []), agregacion) for c in CRITERIOS],
        ])
    return matriz


def procesar(ruta: Path, indice, ventana: int, contexto: int,
             ventana_material: int, solo_con_lecturas: bool, agregacion: str):
    texto = normalizar(leer_txt(ruta), minusculas=False)
    tokens_cs, oracion = [], []
    for k, frase in enumerate(re.split(r"(?<=[.!?])\s+", texto)):
        toks = tokenizar(frase)
        tokens_cs += toks
        oracion += [k] * len(toks)
    tokens = [t.lower() for t in tokens_cs]

    valores = extraer_valores(tokens)
    hallazgos, descartados = buscar(tokens, indice, valores, ventana, contexto)
    menciones = detectar_materiales(tokens_cs, tokens)
    matriz = construir_matriz(menciones, hallazgos, oracion, ventana_material,
                              solo_con_lecturas, agregacion)

    return {
        "documento": ruta.name,
        "n_tokens": len(tokens),
        "n_materiales": len({m[2] for m in menciones}),
        "keywords_sin_valor": {c: descartados.get(c, 0) for c in CRITERIOS},
        "matriz": matriz,
        "hallazgos": hallazgos,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path, nargs="?", default=CARPETA_DEFECTO,
                    help="Carpeta con los archivos .txt (default: materials_co2 junto al script)")
    ap.add_argument("--salida", type=Path, default=SALIDA_DEFECTO,
                    help="Carpeta de salida (un CSV por documento)")
    ap.add_argument("--ventana", type=int, default=10,
                    help="Maxima distancia (en tokens) entre keyword y valor (default 10)")
    ap.add_argument("--contexto", type=int, default=8, help="Tokens de contexto a cada lado")
    ap.add_argument("--ventana-material", type=int, default=25,
                    help="Maxima distancia (en tokens) entre una lectura y su material (default 25)")
    ap.add_argument("--solo-con-lecturas", action="store_true",
                    help="Omitir materiales que no tengan ninguna lectura asociada")
    ap.add_argument("--agregacion", choices=list(AGREGACIONES), default="mean",
                    help="Como combinar varias lecturas del mismo material y criterio (default mean)")
    args = ap.parse_args()

    if not args.carpeta.is_dir():
        raise SystemExit(f"No existe la carpeta: {args.carpeta}")
    archivos = sorted(args.carpeta.rglob("*.txt"))
    if not archivos:
        raise SystemExit(f"No se encontraron .txt en {args.carpeta}")

    args.salida.mkdir(parents=True, exist_ok=True)
    indice = preparar_keywords()
    cabecera = ["material", *ELEMENTOS, *CRITERIOS.keys()]
    detalle = []

    for ruta in archivos:
        res = procesar(ruta, indice, args.ventana, args.contexto,
                       args.ventana_material, args.solo_con_lecturas, args.agregacion)
        nombre = "__".join(ruta.relative_to(args.carpeta).with_suffix("").parts)
        destino = args.salida / f"{nombre}_matriz.csv"
        with open(destino, "w", newline="", encoding="utf-8-sig") as f:Add the repositories you use most.
            w = csv.writer(f)
            w.writerow(cabecera)
            w.writerows(res["matriz"])

        detalle.append({k: res[k] for k in
                        ("documento", "n_tokens", "n_materiales", "keywords_sin_valor", "hallazgos")})
        print(f"{res['documento']}: {len(res['matriz'])} filas -> {destino.name}")

    with open(args.salida / "detalle.json", "w", encoding="utf-8") as f:
        json.dump(detalle, f, ensure_ascii=False, indent=2)

    print(f"\nGuardado en: {args.salida}/ (un *_matriz.csv por documento + detalle.json)")


if __name__ == "__main__":
    main()
