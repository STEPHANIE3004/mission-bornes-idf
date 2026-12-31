"""Carte des 100 points recommandés.

python -m bornes_idf.carte --brut data/brut --resultats data/resultats --sortie docs/carte.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

from bornes_idf.geo import CRS_METRIQUE

# Étiquettes déplacées à la main là où des communes voisines se chevauchent
DECALAGES = {
    "Massy": (-14, -14, "right"),
    "Antony": (14, -3, "left"),
    "Aulnay-sous-Bois": (0, 10, "center"),
    "Le Blanc-Mesnil": (11, -12, "left"),
    "La Courneuve": (0, -20, "center"),
    "Villepinte": (9, -3, "left"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for nom in ("brut", "resultats", "sortie"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    args = parser.parse_args()
    iris = gpd.read_parquet(args.brut / "ign_contours_iris_2026_idf.parquet").to_crs(CRS_METRIQUE)
    plan = pd.read_csv(
        args.resultats / "recommandation_100_points.csv",
        dtype={"code_iris": str, "code_commune": str},
    )
    iris["departement"] = iris["code_insee"].str[:2]
    departements = iris.dissolve("departement")
    choisis = iris.merge(plan, on="code_iris")
    centres = choisis.representative_point()
    choisis = pd.DataFrame(
        {
            "commune": choisis["nom_commune_x"],
            "points": choisis["points_recommandes"],
            "solide": choisis["solidite"].ge(8),
            "x": centres.x * choisis["points_recommandes"],
            "y": centres.y * choisis["points_recommandes"],
        }
    )
    choisis = choisis.groupby("commune").agg(
        points=("points", "sum"), solide=("solide", "first"), x=("x", "sum"), y=("y", "sum")
    )
    choisis["x"] /= choisis["points"]
    choisis["y"] /= choisis["points"]
    fig, ax = plt.subplots(figsize=(10, 9.4))
    departements.plot(ax=ax, color="#f3f1ec", edgecolor="#a8a49a", linewidth=0.8)
    for solide, couleur, nom in (
        (True, "#b3461f", "Commune retenue dans au moins 8 calculs sur 9"),
        (False, "#e0a987", "Commune plus sensible aux hypothèses"),
    ):
        g = choisis[choisis["solide"].eq(solide)]
        ax.scatter(
            g["x"],
            g["y"],
            s=g["points"] * 28,
            color=couleur,
            edgecolor="white",
            linewidth=0.8,
            label=nom,
            zorder=3,
        )
    for nom, g in choisis.iterrows():
        dx, dy, cote = DECALAGES.get(nom, (0, 8 + g["points"] * 0.45, "center"))
        ax.annotate(
            f"{nom} ({g['points']:.0f})",
            (g["x"], g["y"]),
            xytext=(dx, dy),
            textcoords="offset points",
            ha=cote,
            fontsize=8,
            color="#33302a",
        )
    x, y = choisis["x"], choisis["y"]
    ax.set_xlim(x.min() - 9000, x.max() + 9000)
    ax.set_ylim(y.min() - 6000, y.max() + 7000)
    ax.set_axis_off()
    ax.set_title(
        "Où placer 100 nouveaux points de charge en Île-de-France",
        loc="left",
        fontsize=15,
        fontweight="bold",
    )
    legende = ax.legend(loc="lower left", frameon=False, fontsize=9)
    for poignee in legende.legend_handles:
        poignee.set_sizes([70])
    fig.text(
        0.13,
        0.07,
        "Entre parenthèses : points recommandés. Client fictif. Sources : IRVE, INSEE, SDES, IGN.",
        fontsize=8,
        color="#6b675e",
    )
    fig.savefig(args.sortie, dpi=160, bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    main()
