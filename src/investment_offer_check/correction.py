"""Règles de correction de l'extraction, écrites dans le cadrage avant toute mesure (section 8).

Les mêmes règles valent pour le modèle, pour la référence par expressions régulières et pour
l'agent : seules les formes comparées (domaine enregistrable, ou page sur une plateforme
partagée) sont confrontées aux ensembles annotés.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from investment_offer_check.extraction_llm import Extraction
from investment_offer_check.extraction_regex import cle
from investment_offer_check.noms import NomInvalideError
from investment_offer_check.plateformes import identifier
from investment_offer_check.verifications import aplatir

Z_95 = 1.959963984540054


def forme(texte: str, courriel: bool = False) -> str:
    """Forme comparée d'une adresse ; une adresse illisible reste telle quelle, donc hors de
    tout ensemble attendu."""
    try:
        return cle(identifier(texte, courriel=courriel))
    except NomInvalideError:
        return texte.strip().lower()


def attendus(attendu: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Domaines et noms acceptés pour l'entité qui sollicite.

    L'annotation peut donner un ensemble (« domaines », « noms ») ou un seul domaine et un seul
    nom, comme les modèles de mise au point.
    """
    sollicite = attendu["sollicite"]
    domaines = sollicite.get("domaines")
    if domaines is None:
        domaines = [sollicite["domaine"]] if sollicite.get("domaine") else []
    noms = sollicite.get("noms") or [sollicite["nom"]]
    return {forme(d) for d in domaines}, {aplatir(n) for n in noms}


def domaines_du_modele(extraction: Extraction) -> set[str]:
    return {forme(d) for e in extraction.sollicitantes() for d in e.domaines} | {
        forme(c, courriel=True) for e in extraction.sollicitantes() for c in e.courriels
    }


def noms_du_modele(extraction: Extraction) -> set[str]:
    return {aplatir(e.nom) for e in extraction.sollicitantes()}


def ensemble_correct(produits: Iterable[str], acceptes: set[str]) -> bool:
    """Au moins un élément produit est accepté et aucun n'en sort ; si rien n'est attendu,
    rien ne doit être produit."""
    produits = set(produits)
    if not acceptes:
        return not produits
    return bool(produits) and produits <= acceptes


def wilson(succes: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """Intervalle de Wilson à 95 % d'une proportion."""
    if total == 0:
        return 0.0, 1.0
    p = succes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    marge = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return max(0.0, centre - marge), min(1.0, centre + marge)


def newcombe_apparie(
    deux: int, premier_seul: int, second_seul: int, aucun: int, z: float = Z_95
) -> tuple[float, float, float]:
    """Différence de deux proportions mesurées sur les mêmes documents (premier moins second) et
    son intervalle de Newcombe, « méthode 10 » (cadrage, section 8, source [24]).

    Les quatre effectifs sont les documents réussis par les deux méthodes, par la première
    seule, par la seconde seule et par aucune.
    """
    total = deux + premier_seul + second_seul + aucun
    if total == 0:
        return 0.0, -1.0, 1.0
    n1, n2 = deux + premier_seul, deux + second_seul
    p1, p2 = n1 / total, n2 / total
    bas1, haut1 = wilson(n1, total, z)
    bas2, haut2 = wilson(n2, total, z)
    marges = n1 * (total - n1) * n2 * (total - n2)
    produit: float = deux * aucun - premier_seul * second_seul
    if produit > 0:
        produit = max(produit - total / 2, 0.0)
    correlation = produit / math.sqrt(marges) if marges else 0.0
    sous, sur = p1 - bas1, haut2 - p2
    marge_basse = math.sqrt(sous**2 + sur**2 - 2 * correlation * sous * sur)
    sur, sous = haut1 - p1, p2 - bas2
    marge_haute = math.sqrt(sur**2 + sous**2 - 2 * correlation * sur * sous)
    ecart = p1 - p2
    return ecart, max(-1.0, ecart - marge_basse), min(1.0, ecart + marge_haute)
