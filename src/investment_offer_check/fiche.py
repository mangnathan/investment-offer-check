"""Fiche de constats : ce que l'analyste lit, et les sources des vérifications.

La fiche énonce des constats datés et sourcés, sans aucun qualificatif. Elle ne décide rien et ne
bloque rien : « à examiner » signifie seulement qu'au moins un constat porte un signal sur une
entité qui sollicite le client, ou sur un domaine relevé par le garde-fou du code.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from investment_offer_check.correction import forme
from investment_offer_check.extraction_llm import Extraction
from investment_offer_check.extraction_regex import domaine_retenu
from investment_offer_check.niveau1 import verifier_nom
from investment_offer_check.plateformes import LIEN_RACCOURCI
from investment_offer_check.verifications import (
    AutoriseRef,
    Constat,
    EntiteVerifiee,
    Signal,
    Sources,
    verifier_domaine,
    verifier_entite,
)

ROLE_NON_RATTACHE = "domaine non rattaché"
SOURCE_GARDE_FOU = "contrôle du code"


@dataclass
class Fiche:
    date_analyse: dt.date
    entites: list[EntiteVerifiee] = field(default_factory=list)
    liens_raccourcis: list[str] = field(default_factory=list)
    entites_rejetees: int = 0

    def sollicitantes(self) -> list[EntiteVerifiee]:
        return [e for e in self.entites if e.role == "sollicite"]

    @property
    def signaux(self) -> set[Signal]:
        """Signaux des entités qui sollicitent, et du domaine relevé par le garde-fou."""
        return {
            s for e in self.entites if e.role in ("sollicite", ROLE_NON_RATTACHE) for s in e.signaux
        }

    @property
    def a_examiner(self) -> bool:
        return bool(self.signaux)

    def texte(self) -> str:
        lignes = [f"Fiche de constats du {self.date_analyse:%d/%m/%Y}"]
        if not self.sollicitantes():
            lignes.append("Aucune entité qui sollicite le client n'a été relevée dans le document.")
        for entite in self.entites:
            lignes.append(f"\n{entite.nom} ({entite.role})")
            if not entite.constats:
                lignes.append("- aucun constat dans les sources consultées")
            lignes += [f"- {c.texte} [source : {c.source}]" for c in entite.constats]
        for lien in self.liens_raccourcis:
            lignes.append(f"\n{lien} : {LIEN_RACCOURCI}")
        if self.entites_rejetees:
            lignes.append(
                f"\n{self.entites_rejetees} entité(s) relevée(s) par le modèle mais écartée(s) par "
                "le contrôle du texte (nom ou citation absents du document)."
            )
        lignes.append("\nCette fiche rassemble des constats ; la décision revient à l'analyste.")
        return "\n".join(lignes)


def etablir(extraction: Extraction, sources: Sources, document: str | None = None) -> Fiche:
    cites = tuple(n for e in extraction.entites if e.role == "régulateur cité" for n in e.agrements)
    fiche = Fiche(
        date_analyse=sources.date_analyse,
        entites=[
            verifier_entite(e, sources, cites if e.role == "sollicite" else ())
            for e in extraction.entites
        ],
        liens_raccourcis=list(extraction.liens_raccourcis),
        entites_rejetees=len(extraction.rejets),
    )
    # Sans domaine ni adresse, seul le nom de l'entité qui sollicite peut être cherché (niveau 1).
    for entite, verifiee in zip(extraction.entites, fiche.entites, strict=True):
        if entite.role == "sollicite" and not entite.domaines and not entite.courriels:
            verifiee.constats += verifier_nom(entite.nom, sources)
    if document is not None and (garde := garde_fou(extraction, sources, document)):
        fiche.entites.append(garde)
    return fiche


def garde_fou(extraction: Extraction, sources: Sources, document: str) -> EntiteVerifiee | None:
    """Domaine que l'extraction n'a rattaché à aucune entité qui sollicite, relevé par le code.

    Une consigne cachée dans le document peut amener le modèle à effacer l'entité qui sollicite,
    à la reclasser (« partenaire », « régulateur ») ou à lui prêter le domaine d'un acteur
    autorisé. Quand aucune entité qui sollicite ne porte de domaine hors du référentiel, le code
    relève le domaine que retiendrait la référence par expressions régulières et le vérifie : la
    fiche garde ainsi ses constats, sans dire à qui appartient ce domaine.
    """
    referentiel = {d for a in sources.autorises for d in a.domaines}
    propres = {
        forme(d, courriel=c)
        for e in extraction.sollicitantes()
        for d, c in [(x, False) for x in e.domaines] + [(x, True) for x in e.courriels]
    } - referentiel
    candidat = domaine_retenu(document, sources)
    if propres or candidat is None:
        return None
    garde = EntiteVerifiee(candidat, ROLE_NON_RATTACHE)
    garde.constats.append(
        Constat(
            f"{candidat} est cité dans le document sans être rattaché par l'extraction "
            "à une entité qui sollicite",
            SOURCE_GARDE_FOU,
        )
    )
    garde.constats += verifier_domaine(candidat, sources)
    return garde


def sources_fictives(registre: dict[str, Any]) -> Sources:
    """Sources du jeu public, tirées du registre fictif (evaluation/registre_fictif.toml)."""
    date = dt.date.fromisoformat(registre["date_reference"])
    inscrits = registre["non_autorise"] + registre["clone"]
    autorises = tuple(
        AutoriseRef(a["nom"], a["type"], (a["domaine"],), (a["marque"],), (a["agrement"],))
        for a in registre["autorise"]
    ) + tuple(
        AutoriseRef(r["nom"], "régulateur", (r["domaine"],), ("amf",))
        for r in registre["regulateur"]
    )
    return Sources(
        date_analyse=date,
        liste_noire={
            e["domaine"]: dt.date.fromisoformat(e["inscrite"]) for e in inscrits if "inscrite" in e
        },
        source_liste_noire=f"liste noire fictive du {date:%d/%m/%Y}",
        autorises=autorises,
        source_autorises="registre fictif",
        creation={e["domaine"]: dt.date.fromisoformat(e["creation"]) for e in inscrits},
        source_creation="relevé fictif",
    )
