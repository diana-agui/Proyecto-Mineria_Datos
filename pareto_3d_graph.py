import argparse
import csv
import re

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.tri import Triangulation


def nombre(m):
    if re.fullmatch(r"[A-Za-z0-9]+", m) and re.search(r"\d", m):
        return "$\\mathrm{" + re.sub(r"(\d+)", r"_{\1}", m) + "}$"
    return m


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description="3D Pareto chart: response, recovery, sensitivity")
    ap.add_argument("entrada", nargs="?", default="pareto_frontier.csv")
    ap.add_argument("--salida", default="pareto_front_3d")
    ap.add_argument("--elev", type=float, default=22, help="view elevation angle")
    ap.add_argument("--azim", type=float, default=-55, help="view rotation angle")
    ap.add_argument("--mostrar", action="store_true", help="open an interactive window to rotate it")
    a = ap.parse_args()

    pts = []
    with open(a.entrada, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            x, y, z = num(r["response_time"]), num(r["recovery_time"]), num(r["sensitivity"])
            if x is None or y is None or z is None:
                continue  # needs all three metrics
            pts.append({"m": r["material"], "clave": f"{r['material']} ({r['documento']})",
                        "x": x, "y": y, "z": z, "pareto": r["is_pareto"] == "True",
                        "dom": [d.strip() for d in r["dominated_by"].split(";") if d.strip() and d != "None"]})
    if not pts:
        raise SystemExit("No materials with response, recovery and sensitivity all reported.")

    por_clave = {p["clave"]: p for p in pts}
    frente = [p for p in pts if p["pareto"]]

    fig = plt.figure(figsize=(7.5, 6.2))
    ax = fig.add_subplot(111, projection="3d")

    # front surface joining the Pareto-optimal points (illustrative)
    if len(frente) >= 3:
        try:
            tri = Triangulation([p["x"] for p in frente], [p["y"] for p in frente])
            ax.plot_trisurf([p["x"] for p in frente], [p["y"] for p in frente],
                            [p["z"] for p in frente], triangles=tri.triangles,
                            color="#1f4e8c", alpha=0.18, edgecolor="#1f4e8c", linewidth=0.9)
        except (RuntimeError, ValueError):  # points in a straight line
            ordenados = sorted(frente, key=lambda p: p["x"])
            ax.plot([p["x"] for p in ordenados], [p["y"] for p in ordenados],
                    [p["z"] for p in ordenados], color="#1f4e8c", linewidth=1.5)
    elif len(frente) == 2:
        ax.plot([p["x"] for p in frente], [p["y"] for p in frente],
                [p["z"] for p in frente], color="#1f4e8c", linewidth=1.5)

    # dashed link from each dominated material to the material(s) that dominate it
    for p in pts:
        for k in p["dom"]:
            q = por_clave.get(k)
            if q:
                ax.plot([p["x"], q["x"]], [p["y"], q["y"]], [p["z"], q["z"]],
                        color="#999999", linewidth=0.8, linestyle="--")

    for p in pts:
        if p["pareto"]:
            ax.scatter(p["x"], p["y"], p["z"], s=55, color="#1f4e8c", edgecolor="black",
                       linewidth=0.8, depthshade=False)
        else:
            ax.scatter(p["x"], p["y"], p["z"], s=55, facecolor="white", edgecolor="#777777",
                       linewidth=1.2, depthshade=False)
        ax.text(p["x"], p["y"], p["z"], "  " + nombre(p["m"]), fontsize=8,
                color="black" if p["pareto"] else "#555555")

    ax.set_xlabel("Response time (s)\nlower is better", fontsize=8, labelpad=6)
    ax.set_ylabel("Recovery time (s)\nlower is better", fontsize=8, labelpad=6)
    ax.set_zlabel("Sensitivity (as reported)\nhigher is better", fontsize=8, labelpad=6)
    ax.set_zlim(bottom=0)
    ax.tick_params(labelsize=7)
    ax.view_init(elev=a.elev, azim=a.azim)

    ax.legend(handles=[
        Line2D([], [], marker="o", linestyle="", markerfacecolor="#1f4e8c", markeredgecolor="black", label="Pareto optimal"),
        Line2D([], [], marker="o", linestyle="", markerfacecolor="white", markeredgecolor="#777777", label="Dominated"),
        Line2D([], [], color="#1f4e8c", alpha=0.6, linewidth=6, label="Front surface (illustrative)"),
        Line2D([], [], color="#999999", linestyle="--", label="Dominated → dominator"),
    ], fontsize=7, loc="upper left")

    fig.tight_layout()
    fig.savefig(a.salida + ".png", dpi=200)
    fig.savefig(a.salida + ".pdf")
    print(f"Saved {a.salida}.png and .pdf | {len(pts)} materials, {len(frente)} Pareto optimal")
    if a.mostrar:
        plt.show()


if __name__ == "__main__":
    main()
