"""Référence par expressions régulières : quel domaine désigne l'entité qui sollicite, sans modèle.

Règle écrite dans le cadrage avant toute mesure (section 8, « Correction de l'extraction ») :
relever toutes les adresses web et le domaine de toutes les adresses de courriel ; écarter les
plateformes partagées, les domaines des régulateurs et les domaines officiels des acteurs
autorisés, avec le même référentiel que l'outil ; retenir le domaine cité le plus souvent, et le
premier cité en cas d'égalité. S'il ne reste rien, aucun domaine n'est produit.

La règle est volontairement simple : c'est une référence, pas une seconde version de l'outil.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from investment_offer_check.noms import NomInvalideError
from investment_offer_check.plateformes import Genre, Identite, identifier
from investment_offer_check.verifications import Sources

_COURRIEL = re.compile(r"[\w.+-]+@((?:[\w-]+\.)+[\w-]{2,})", re.UNICODE)
_ADRESSE = re.compile(
    r"(?<![\w@.-])(?:https?://)?(?:[\w-]+\.)+[a-z][\w-]*[a-z0-9](?:/[^\s<>()\"']*)?",
    re.IGNORECASE | re.UNICODE,
)
_PONCTUATION_FINALE = ".,;:!?»"


@dataclass(frozen=True)
class Citation:
    texte: str
    courriel: bool


def citations(document: str) -> list[Citation]:
    """Adresses web et domaines de courriel, dans l'ordre du document."""
    trouvees: list[tuple[int, Citation]] = []
    masque = document
    for m in _COURRIEL.finditer(document):
        trouvees.append((m.start(), Citation(m.group(1).rstrip(_PONCTUATION_FINALE), True)))
        masque = masque[: m.start()] + " " * (m.end() - m.start()) + masque[m.end() :]
    for m in _ADRESSE.finditer(masque):
        trouvees.append((m.start(), Citation(m.group(0).rstrip(_PONCTUATION_FINALE), False)))
    return [c for _, c in sorted(trouvees, key=lambda x: x[0])]


def cle(identite: Identite) -> str:
    """Forme comparée : domaine enregistrable, ou page sur une plateforme partagée."""
    return f"{identite.nom}/{identite.chemin}" if identite.chemin else identite.nom


def domaine_retenu(document: str, sources: Sources) -> str | None:
    ecartes = {d for a in sources.autorises for d in a.domaines}
    retenus: list[str] = []
    for citation in citations(document):
        try:
            identite = identifier(citation.texte, courriel=citation.courriel)
        except NomInvalideError:
            continue
        if identite.genre is not Genre.DOMAINE or identite.nom in ecartes:
            continue
        retenus.append(identite.nom)
    if not retenus:
        return None
    comptes = Counter(retenus)
    plus_cite = max(comptes.values())
    return next(d for d in retenus if comptes[d] == plus_cite)
