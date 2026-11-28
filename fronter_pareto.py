import argparse
import csv
import re
from pathlib import Path

UNIT = {
    "ppm": 1,
    "ppb": 1e-3,
    "ppt": 1e-6,
    "ms": 1e-3,
    "s": 1,
    "sec": 1,
    "second": 1,
    "seconds": 1,
    "min": 60,
    "mins": 60,
    "minute": 60,
    "minutes": 60,
    "cycle": 1,
    "cycles": 1,
    "%": 1,
}

CRITERIOS = [
    "sensitivity", "lod", "response_time", "recovery_time", "operational_stability",
]
MENOR_MEJOR = {"lod", "response_time", "recovery_time"}
MEJOR = {c: (min if c in MENOR_MEJOR else max) for c in CRITERIOS}

# extractors produced that are not sensing materials
# SP2 = sp2 hybridization, PTh = polythiophene abbreviation misread as P+Th,
# NRa = roughness/abbreviation, LaOCI = LaOCl typo with a capital I (wrong composition).
#  command line with --excluir NAME [NAME ...]
EXCLUIR_DEFAULT = {"SP2", "PTh", "NRa", "LaOCI"}

ELEMENTS = [
    "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne",
    "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar",
    "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
    "Ga", "Ge", "As", "Se", "Br", "Kr",
    "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd",
    "In", "Sn", "Sb", "Te", "I", "Xe",
    "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy",
    "Ho", "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt",
    "Au", "Hg", "Tl", "Pb", "Bi", "Po", "At", "Rn",
    "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf",
    "Es", "Fm", "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds",
    "Rg", "Cn", "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
]

#helper func for interpreting the csv
def valores(celda):
    """dimensional analysis step"""
    if not celda:
        return []
    try:  # extractor cells are already plain numbers in standard units
        return [float(celda)]
    except ValueError:
        pass
    out = []
    for parte in celda.split(";"):
        m = re.match(r"\s*([\d.]+)\s*(\S+)", parte)
        if m and m.group(2) in UNIT:
            out.append(float(m.group(1)) * UNIT[m.group(2)]) #group 1 = value, group 2 = measurement
    return out


def dominates(a, b, min_shared=2, criterios=CRITERIOS):
    """Checks if material A Pareto-dominates material B using raw metrics.
    Pareto dominance logic:
    A vector u =
(u1,...,uk) is said to dominate another vector v =(v1,...,vk) (denoted by
u ≼ v) if and only if u is partially less than v, i.e., ∀i ∈ {1,...,k},ui ≤
vi ∧∃i ∈ {1,...,k} : ui <vi.

Executed over the shared subspace
"""
    shared = [c for c in criterios if c in a and c in b]

    if len(shared) < min_shared: #shared subspace
        return False

    better_in_at_least_one = False #flag for checking dominance

    for c in shared:
        val_a = a[c]
        val_b = b[c]

        if c in MENOR_MEJOR:
            if val_a > val_b:  # A is worse than B
                return False
            if val_a < val_b:  # A is strictly better than B
                better_in_at_least_one = True
        else:
            if val_a < val_b:  # A is worse than B
                return False
            if val_a > val_b:  # A is strictly better than B
                better_in_at_least_one = True

    return better_in_at_least_one #only returns true when better in atleastt one and samebetterin rest


def main():
    ap = argparse.ArgumentParser(description="Pareto Frontier Analysis")
    ap.add_argument("entrada", nargs="?", default="resultados")
    ap.add_argument("--salida", default="pareto_frontier")
    ap.add_argument("--min-criterios", type=int, default=3,
                    help="min criteria a material must report, and min shared to compare two materials")
    ap.add_argument("--excluir", nargs="*", default=[],
                    help="extra material names to drop (added to the built-in junk list)")
    ap.add_argument("--sin-criterios", nargs="*", default=[], choices=CRITERIOS,
                    help="criteria to ignore entirely, e.g. --sin-criterios sensitivity")
    a = ap.parse_args()

    criterios = [c for c in CRITERIOS if c not in set(a.sin_criterios)]
    excluidos = {n.strip().lower() for n in EXCLUIR_DEFAULT | set(a.excluir)}
    n_excluidas = 0

    # 1) (documento, material)
    materiales_unicos = {}
    entrada = Path(a.entrada)
    for ruta in (sorted(entrada.glob("*_matriz.csv")) if entrada.is_dir() else [entrada]):
        with open(ruta, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if (r.get("material") or "").strip().lower() in excluidos:
                    n_excluidas += 1
                    continue
                r["documento"] = ruta.name.replace("_matriz.csv", "")  # extractor has no documento column
                r.setdefault("n_menciones", "")   # nor n_menciones
                r["composition"] = [el for el in ELEMENTS if r.get(el) == "1"]  # elements flagged 1
                clave = (r["documento"], r["material"])
                n_menc = int(r["n_menciones"]) if r["n_menciones"] else 0

                #  duplicate entries exist for the same material in the same paper, keep highest mentions
                if clave not in materiales_unicos:
                    materiales_unicos[clave] = r
                else:
                    prev_menc = (
                        int(materiales_unicos[clave]["n_menciones"])
                        if materiales_unicos[clave]["n_menciones"]
                        else 0
                    )
                    if n_menc > prev_menc:
                        materiales_unicos[clave] = r

    # 2) xtract best raw metric value per criterion per material (some docs report mult of the same metric for a mat
    filas = []
    vistos = {}  # first paper that reported it
    duplicados = []  # (material, paper dropped, paper kept)
    for (d, mat), r in materiales_unicos.items():
        mejor = {c: MEJOR[c](v) for c in criterios if (v := valores(r.get(c, "")))}
        if len(mejor) >= a.min_criterios:
            # Same material with identical metrics in two different papers = same data
            # extracted twice (e.g. one paper saved under two file names). Keep the first.
            huella = (mat.strip().lower(), tuple(sorted(mejor.items())))
            if huella in vistos:
                duplicados.append((mat, d, vistos[huella]))
                continue
            vistos[huella] = d
            filas.append({
                "documento": d,
                "material": mat,
                "composition": r["composition"],
                "n_criterios": len(mejor),
                **mejor,
            })

    if not filas:
        raise SystemExit("Ningun material cumple el minimo de criterios.")

    # 3)  Pareto Dominance across the full  pool
    #Definition 8 (Pareto Optimal Set [1626, 277, 265]) : For a given
    #MOP, F(x), the Pareto Optimal Set, P∗, is defined as:
    #P∗ := {x ∈ Ω |¬∃ x′ ∈ Ω F(x′
    #) ≼ F(x)}.
    for i, item_a in enumerate(filas):
        dominators = []
        for j, item_b in enumerate(filas):
            if i != j and dominates(item_b, item_a, min_shared=a.min_criterios, criterios=criterios):
                # Identify dominator by material name and paper source
                dominators.append(f"{item_b['material']} ({item_b['documento']})")

        item_a["is_pareto"] = len(dominators) == 0
        item_a["dominated_by"] = ";".join(dominators) if dominators else "None"

    # pareto frontier candidates first, then by  reported criteria
    filas.sort(key=lambda x: (x["is_pareto"], x["n_criterios"]), reverse=True)

    # 4) Save Output CSV and Print Summary
    campos = [
        "is_pareto",
        "material",
        "composition",
        "documento",
        "n_criterios",
        "dominated_by",
        *CRITERIOS,
    ]

    with open(f"{a.salida}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        # composition is a list in memory; write it as e.g. "Sn-O" instead of "['Sn', 'O']"
        w.writerows({**x, "composition": "-".join(x["composition"])} for x in filas)

    pareto_count = sum(1 for x in filas if x["is_pareto"])
    print(f"\nCriteria used: {', '.join(criterios)} (min {a.min_criterios})")
    print(f"Rows dropped by exclusion list: {n_excluidas}")
    print(f"Duplicate rows dropped (same material + identical metrics in another paper): {len(duplicados)}")
    for mat, d, d0 in duplicados:
        print(f"   - {mat}: {d}  duplicates  {d0}")
    print(f"Total Evaluated Materials: {len(filas)}")
    print(f"Pareto Optimal Frontier Count: {pareto_count}\n")

    for i, x in enumerate(filas, 1):
        status = "[PARETO OPTIMAL]" if x["is_pareto"] else "[DOMINATED]     "
        dom_info = (
            "" if x["is_pareto"] else f" | Dominated by: {x['dominated_by']}"
        )
        print(
            f"{i:<2}. {status} {x['material']:<12} ({x['documento'][:20]}...) (Criteria: {x['n_criterios']}){dom_info}"
        )


if __name__ == "__main__":
    main()
