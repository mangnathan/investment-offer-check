"""Schéma « Fonctionnement » du README, en SVG, pour les thèmes clair et sombre.

Une image fixe plutôt qu'un diagramme Mermaid, que GitHub dessine avec un script chargé à part.

    uv run python scripts/docs/readme_diagram.py
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

SORTIE = Path("docs/images")
POLICE = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
LARGEUR_BOITE, HAUTEUR_BOITE, ECART, MARGE = 164, 60, 34, 12
LARGEUR = 2 * MARGE + 5 * LARGEUR_BOITE + 4 * ECART
HAUTEUR = 404
Y_NIVEAU_2, Y_SOURCES, Y_NIVEAU_1 = 92, 204, 316
THEMES = {
    "clair": {
        "neutre": "#f6f8fa",
        "modele": "#fff1e5",
        "code": "#ddf4ff",
        "bord": "#d0d7de",
        "bord_modele": "#bc4c00",
        "bord_code": "#0969da",
        "texte": "#1f2328",
        "discret": "#59636e",
        "fleche": "#6e7781",
    },
    "sombre": {
        "neutre": "#161b22",
        "modele": "#3d2410",
        "code": "#0c2d4d",
        "bord": "#3d444d",
        "bord_modele": "#f0883e",
        "bord_code": "#4493f8",
        "texte": "#e6edf3",
        "discret": "#9198a1",
        "fleche": "#8b949e",
    },
}
# colonne, ordonnée, genre, titre, détail
BOITES = (
    (0, Y_NIVEAU_2, "neutre", "Document reçu", "courriel, conversation"),
    (1, Y_NIVEAU_2, "modele", "Extraction", "qui sollicite le client ?"),
    (2, Y_NIVEAU_2, "code", "Vérifications", "de chaque entité citée"),
    (3, Y_NIVEAU_2, "code", "Fiche de constats", "datés et sourcés"),
    (4, Y_NIVEAU_2, "neutre", "Analyste fraude", "décide"),
    (2, Y_SOURCES, "neutre", "Listes et registres", "AMF, REGAFI, domaines"),
    (0, Y_NIVEAU_1, "neutre", "Nom du bénéficiaire", "saisi pour le virement"),
    (2, Y_NIVEAU_1, "code", "Recherche du nom", "sans modèle de langage"),
)
DESCRIPTION = (
    "Niveau 2 : le document reçu par le client est lu par un modèle de langage, qui extrait qui "
    "sollicite le client ; le code vérifie chaque entité citée dans les listes et les registres et "
    "établit une fiche de constats datés et sourcés ; l'analyste fraude décide. En variante, un "
    "agent consulte les vérifications avant de rendre son extraction. Niveau 1 : le nom du "
    "bénéficiaire saisi pour le virement est cherché par le code dans les mêmes listes."
)


def gauche(colonne: int) -> int:
    return MARGE + colonne * (LARGEUR_BOITE + ECART)


def milieu(colonne: int) -> float:
    return gauche(colonne) + LARGEUR_BOITE / 2


def texte(
    x: float,
    y: float,
    contenu: str,
    couleur: str,
    taille: float,
    gras: bool = False,
    ancre: str = "",
) -> str:
    poids = ' font-weight="600"' if gras else ""
    position = f' text-anchor="{ancre}"' if ancre else ""
    return (
        f'<text x="{x}" y="{y}" font-size="{taille}"{poids}{position} '
        f'fill="{couleur}">{escape(contenu)}</text>'
    )


def rectangle(x: float, y: float, large: float, haut: float, genre: str, t: dict[str, str]) -> str:
    bord = t.get(f"bord_{genre}", t["bord"])
    return (
        f'<rect x="{x}" y="{y}" width="{large}" height="{haut}" rx="8" '
        f'fill="{t[genre]}" stroke="{bord}"/>'
    )


def boite(colonne: int, y: int, genre: str, titre: str, detail: str, t: dict[str, str]) -> str:
    x = milieu(colonne)
    return (
        rectangle(gauche(colonne), y, LARGEUR_BOITE, HAUTEUR_BOITE, genre, t)
        + texte(x, y + 26, titre, t["texte"], 14.5, gras=True, ancre="middle")
        + texte(x, y + 45, detail, t["discret"], 12.5, ancre="middle")
    )


def fleche(chemin: str, t: dict[str, str], options: str = "") -> str:
    return (
        f'<path d="{chemin}" fill="none" stroke="{t["fleche"]}" stroke-width="1.6" '
        f'marker-end="url(#pointe)"{options}/>'
    )


def legende(t: dict[str, str]) -> str:
    y, morceaux = 14, []
    for x, genre, libelle in (
        (gauche(3) - 30, "modele", "modèle de langage"),
        (gauche(4) - 16, "code", "code, sans modèle"),
    ):
        morceaux.append(rectangle(x, y, 22, 14, genre, t).replace('rx="8"', 'rx="3"'))
        morceaux.append(texte(x + 29, y + 12, libelle, t["discret"], 12.5))
    return "".join(morceaux)


def svg(t: dict[str, str]) -> str:
    centre_2 = Y_NIVEAU_2 + HAUTEUR_BOITE / 2
    centre_1 = Y_NIVEAU_1 + HAUTEUR_BOITE / 2
    bas_2 = Y_NIVEAU_2 + HAUTEUR_BOITE
    pointille = ' stroke-dasharray="5 4" marker-start="url(#pointe)"'
    parties = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{LARGEUR}" height="{HAUTEUR}" '
        f'viewBox="0 0 {LARGEUR} {HAUTEUR}" font-family="{POLICE}" role="img" '
        f'aria-label="{escape(DESCRIPTION)}">',
        '<defs><marker id="pointe" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        f'fill="{t["fleche"]}"/></marker></defs>',
        texte(MARGE, 26, "Niveau 2 : le document reçu par le client", t["texte"], 14.5, gras=True),
        texte(
            MARGE,
            Y_NIVEAU_1 - 14,
            "Niveau 1 : au moment du virement",
            t["texte"],
            14.5,
            gras=True,
        ),
        legende(t),
    ]
    for depart in range(4):
        debut = gauche(depart) + LARGEUR_BOITE
        parties.append(fleche(f"M{debut + 2},{centre_2} H{gauche(depart + 1) - 2}", t))
    # L'agent consulte les vérifications avant de rendre son extraction.
    haut = Y_NIVEAU_2 - 20
    parties.append(
        fleche(
            f"M{milieu(1)},{Y_NIVEAU_2 - 2} V{haut} H{milieu(2)} V{Y_NIVEAU_2 - 2}", t, pointille
        )
    )
    parties.append(
        texte(
            (milieu(1) + milieu(2)) / 2,
            haut - 8,
            "variante « agent » : consulte avant de répondre",
            t["discret"],
            12.5,
            ancre="middle",
        )
    )
    parties.append(fleche(f"M{milieu(2)},{Y_SOURCES - 2} V{bas_2 + 2}", t))
    parties.append(fleche(f"M{milieu(2)},{Y_SOURCES + HAUTEUR_BOITE + 2} V{Y_NIVEAU_1 - 2}", t))
    parties.append(fleche(f"M{gauche(0) + LARGEUR_BOITE + 2},{centre_1} H{gauche(2) - 2}", t))
    parties.append(
        fleche(f"M{gauche(2) + LARGEUR_BOITE + 2},{centre_1} H{milieu(3)} V{bas_2 + 2}", t)
    )
    parties += [boite(*b, t) for b in BOITES]
    parties.append("</svg>")
    return "\n".join(parties) + "\n"


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    for nom, theme in THEMES.items():
        chemin = SORTIE / f"schema-{nom}.svg"
        chemin.write_text(svg(theme), encoding="utf-8", newline="\n")
        print(f"écrit : {chemin}")


if __name__ == "__main__":
    main()
