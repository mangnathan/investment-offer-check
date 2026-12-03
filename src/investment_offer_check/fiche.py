"""Fiche de constats : ce que l'analyste lit, et les sources des vérifications.

La fiche énonce des constats datés et sourcés, sans aucun qualificatif. Elle ne décide rien et ne
bloque rien : « à examiner » signifie seulement qu'au moins un constat porte un signal sur une
entité qui sollicite le client.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from investment_offer_check.extraction_llm import Extraction
from investment_offer_check.plateformes import LIEN_RACCOURCI
from investment_offer_check.verifications import (
    AutoriseRef,
    EntiteVerifiee,
    Signal,
    Sources,
    verifier_entite,
)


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
        return {s for e in self.sollicitantes() for s in e.signaux}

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


def etablir(extraction: Extraction, sources: Sources) -> Fiche:
    cites = tuple(n for e in extraction.entites if e.role == "régulateur cité" for n in e.agrements)
    return Fiche(
        date_analyse=sources.date_analyse,
        entites=[
            verifier_entite(e, sources, cites if e.role == "sollicite" else ())
            for e in extraction.entites
        ],
        liens_raccourcis=list(extraction.liens_raccourcis),
        entites_rejetees=len(extraction.rejets),
    )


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
