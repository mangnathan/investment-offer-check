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
