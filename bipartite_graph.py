"""Bipartite graph: articles <-> individual materials.

Reads every *_matriz.csv in a folder. Each file is one article (name taken
from the filename). Each row is a material reported by that article.
Junk material names (exclusion list) are dropped before building the graph.

Usage:
    python plot_bipartite.py resultados_NEW
    python plot_bipartite.py resultados_NEW --solo-compartidos
    python plot_bipartite.py resultados_NEW --min-criterios 1 --excluir PPm HC1
"""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CRITERIOS = ["sensitivity", "lod", "response_time", "recovery_time",
             "operational_stability"]
EXCLUIDOS = {"SP2", "PTH", "NRA", "LAOCI"}  # compared case-insensitively


def clave(m):
    return m.strip().upper()


def leer(carpeta, excluidos, min_crit, modo="materiales"):
    """Return {articulo: set(material_key)} and {material_key: Counter(spellings)}."""
    enlaces = defaultdict(Counter)
    grafias = defaultdict(Counter)
    quitadas = 0
    archivos = sorted(Path(carpeta).glob("*_matriz.csv"))
    if not archivos:
        raise SystemExit(f"No *_matriz.csv files found in '{carpeta}'.")
    for p in archivos:
        articulo = p.name[: -len("_matriz.csv")]
        with open(p, encoding="utf-8-sig", newline="") as f:
            lector = csv.DictReader(f)
            cab = lector.fieldnames or []
            if "material" in cab and "sensitivity" in cab:
                elementos = cab[cab.index("material") + 1: cab.index("sensitivity")]
            else:
                elementos = []
            for r in lector:
                m = (r.get("material") or "").strip()
                if not m:
                    continue
                if clave(m) in excluidos:
                    quitadas += 1
                    continue
                n = sum(1 for c in CRITERIOS if (r.get(c) or "").strip())
                if n < min_crit:
                    continue
                if modo == "elementos":
                    for el in elementos:
                        if (r.get(el) or "").strip() == "1":
                            enlaces[articulo][el] += 1  # weight = materials with that element
                            grafias[el][el] += 1
                else:
                    enlaces[articulo][clave(m)] += 1
                    grafias[clave(m)][m] += 1
    return enlaces, grafias, quitadas, len(archivos)


def ordenar(enlaces, materiales):
    """Barycenter ordering to reduce edge crossings."""
    arts = sorted(enlaces)
    mats = sorted(materiales)
    for _ in range(4):
        pos_a = {a: i for i, a in enumerate(arts)}
        mats.sort(key=lambda m: sum(pos_a[a] for a in arts if m in enlaces[a])
                  / max(1, sum(1 for a in arts if m in enlaces[a])))
        pos_m = {m: i for i, m in enumerate(mats)}
        arts.sort(key=lambda a: sum(pos_m[m] for m in enlaces[a])
                  / max(1, len(enlaces[a])))
    return arts, mats


def formato(m):
    return m


def main():
    ap = argparse.ArgumentParser(description="Bipartite graph articles <-> materials")
    ap.add_argument("carpeta", nargs="?", default="resultados")
    ap.add_argument("--salida", default="grafo_bipartito")
    ap.add_argument("--nodos", choices=["materiales", "elementos"], default="materiales",
                    help="link articles to materials or to periodic-table elements")
    ap.add_argument("--excluir", nargs="*", default=[],
                    help="extra material names to drop (added to the default list)")
    ap.add_argument("--min-criterios", type=int, default=0,
                    help="keep only materials reporting at least this many criteria (default 0 = all)")
    ap.add_argument("--solo-compartidos", action="store_true",
                    help="draw only nodes (materials/elements) reported by 2+ articles")
    a = ap.parse_args()

    excl = EXCLUIDOS | {clave(x) for x in a.excluir}
    enlaces, grafias, quitadas, n_archivos = leer(a.carpeta, excl, a.min_criterios, a.nodos)

    grado = Counter(m for ms in enlaces.values() for m in ms)  # articles per material
    if a.solo_compartidos:
        enlaces = {art: Counter({m: w for m, w in ms.items() if grado[m] >= 2}) for art, ms in enlaces.items()}
        enlaces = {art: ms for art, ms in enlaces.items() if ms}
        grado = Counter(m for ms in enlaces.values() for m in ms)

    materiales = set(grado)
    if not enlaces:
        raise SystemExit("No links to draw with these options.")
    arts, mats = ordenar(enlaces, materiales)
    nombre = {m: grafias[m].most_common(1)[0][0] for m in mats}
    et = "Element" if a.nodos == "elementos" else "Material"

    # edge list
    with open(a.salida + "_aristas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["articulo", a.nodos[:-1] if a.nodos == "materiales" else "elemento", "n_materiales"])
        for art in arts:
            for m in sorted(enlaces[art]):
                w.writerow([art, nombre[m], enlaces[art][m]])

    # layout: articles left, materials right
    def ys(n):
        return {i: 1 - (i + 0.5) / n for i in range(n)}

    ya = {art: y for art, y in zip(arts, ys(len(arts)).values())}
    ym = {m: y for m, y in zip(mats, ys(len(mats)).values())}
    filas = max(len(arts), len(mats))
    fig, ax = plt.subplots(figsize=(11, max(5, 0.28 * filas)))

    for art in arts:
        for m in enlaces[art]:
            comp = grado[m] >= 2
            ax.plot([0, 1], [ya[art], ym[m]],
                    color="#1f4e8c" if comp else "#999999",
                    alpha=0.45 if comp else 0.25,
                    linewidth=min(0.8 + 0.3 * (enlaces[art][m] - 1), 3), zorder=1)

    for art in arts:
        ax.scatter(0, ya[art], s=30 + 12 * len(enlaces[art]), marker="s",
                   color="#d98324", edgecolor="black", linewidth=0.6, zorder=3)
        ax.annotate(art if len(art) <= 30 else art[:28] + "..", (0, ya[art]),
                    xytext=(-8, 0), textcoords="offset points",
                    ha="right", va="center", fontsize=7)
    for m in mats:
        comp = grado[m] >= 2
        ax.scatter(1, ym[m], s=30 + 25 * grado[m], marker="o",
                   color="#1f4e8c" if comp else "white",
                   edgecolor="black" if comp else "#777777",
                   linewidth=0.8, zorder=3)
        ax.annotate(f"{nombre[m]} ({grado[m]})", (1, ym[m]), xytext=(8, 0),
                    textcoords="offset points", ha="left", va="center",
                    fontsize=7, color="black" if comp else "#555555")

    ax.scatter([], [], s=50, marker="s", color="#d98324", edgecolor="black", label="Article")
    ax.scatter([], [], s=50, color="#1f4e8c", edgecolor="black",
               label=f"{et} reported by 2+ articles")
    ax.scatter([], [], s=50, color="white", edgecolor="#777777",
               label=f"{et} reported by 1 article")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=8,
              frameon=False)
    ax.set_xlim(-0.55, 1.45)
    ax.set_ylim(-0.02, 1.06)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(a.salida + ".png", dpi=200)
    fig.savefig(a.salida + ".pdf")

    # console summary
    n_aristas = sum(len(v) for v in enlaces.values())
    print(f"Files read: {n_archivos} | articles with materials: {len(arts)} | "
          f"{a.nodos}: {len(mats)} | links: {n_aristas}")
    print(f"Rows dropped by exclusion list: {quitadas}")
    comp = [m for m in mats if grado[m] >= 2]
    print(f"{et}s in 2+ articles: {len(comp)}")
    for m, g in grado.most_common(10):
        if g >= 2:
            print(f"  {nombre[m]}: {g} articles")
    top = sorted(arts, key=lambda x: -len(enlaces[x]))[:5]
    print(f"Articles linked to the most {a.nodos}:")
    for art in top:
        print(f"  {art}: {len(enlaces[art])} {a.nodos}")
    print(f"Saved {a.salida}.png, {a.salida}.pdf and {a.salida}_aristas.csv")


if __name__ == "__main__":
    main()
