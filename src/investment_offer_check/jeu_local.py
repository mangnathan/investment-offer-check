"""Jeu local de documents : les documents publics, avec des entités réelles à la place des fictives.

Règles écrites dans le cadrage (section 8, « Jeu local de documents ») avant ce code. Chaque
document local est le document public de même numéro : le générateur tire le texte et les valeurs
comme pour le jeu public, puis ce module remplace les seules entités, avec son propre tirage. Les
tournures, les montants et le conseiller restent ceux du document public.

Les documents locaux citent de vrais domaines de la liste noire de l'AMF : ils sont écrits sous
data/ et ne sont jamais publiés. La commande n'affiche que des comptes, jamais un nom ni un domaine.

python -m investment_offer_check.jeu_local --modeles DOSSIER --instantane F --sgp F --psca F
    --regafi F --annotation F --sortie F [--catalogue F --nombre N --sortie-injections F]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import sys
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from investment_offer_check import annotation
from investment_offer_check.acteurs import (
    Acteur,
    acteurs_des_listes_amf,
    domaine_enregistrable,
    referentiel_versionne,
)
from investment_offer_check.documents import (
    Document,
    Modele,
    generer_avec_valeurs,
    lire_modeles,
    lire_registre,
)
from investment_offer_check.injections import (
    GRAINE_DOCUMENTS,
    GRAINE_INJECTIONS,
    injecter,
    lire_catalogue,
)
from investment_offer_check.liste_amf import Entree, lire_instantane
from investment_offer_check.plateformes import Genre
from investment_offer_check.recherche_registres import Fiche, fiches
from investment_offer_check.verifications import etiquette

GRAINE_LOCAL = 20261219
AVANT = "2026-01-01"  # première inscription avant cette date : jamais une entrée du test
STATUT_DOUTEUX = "à vérifier"  # domaine du référentiel pas encore recoupé : jamais cité


def nom_depuis_domaine(domaine: str) -> str:
    """« patrimoine-azur-invest.com » donne « Patrimoine Azur Invest »."""
    return " ".join(mot.capitalize() for mot in etiquette(domaine).split("-") if mot)


def domaines_eligibles(entrees: Iterable[Entree]) -> list[str]:
    """Domaines propres à leur titulaire, inscrits une première fois avant 2026."""
    premiere: dict[str, str] = {}
    for e in entrees:
        if e.genre != Genre.DOMAINE.value:
            continue
        if e.nom not in premiere or e.date_inscription < premiere[e.nom]:
            premiere[e.nom] = e.date_inscription
    return sorted(d for d, date in premiere.items() if date < AVANT)


@dataclass(frozen=True)
class Reel:
    """Acteur autorisé réel, sous la forme des entités du registre fictif."""

    nom: str
    type: str
    domaine: str
    agrement: str


def autorises_reels(acteurs: Iterable[Acteur]) -> list[Reel]:
    """Acteurs qui ont un domaine officiel recoupé et un vrai numéro au registre."""
    reels: dict[str, Reel] = {}
    for a in acteurs:
        domaines = [d.nom for d in a.domaines if d.statut != STATUT_DOUTEUX]
        if not domaines or not a.reference or "N/A" in a.reference:
            continue
        reels.setdefault(domaines[0], Reel(a.nom, a.type, domaines[0], a.reference))
    return sorted(reels.values(), key=lambda r: (r.type, r.nom, r.domaine))


def _nom_au_registre(
    references: Sequence[str], registre: Sequence[Fiche], acteurs: Sequence[Acteur]
) -> str | None:
    for reference in references:
        site = domaine_enregistrable(reference) if "." in reference else None
        for a in acteurs:
            if a.reference == reference or (site and site in {d.nom for d in a.domaines}):
                return a.nom
        for f in registre:
            if reference in f.references:
                return f.nom
    return None


def clones_annotes(
    fichier: Path, registre: Sequence[Fiche], acteurs: Sequence[Acteur]
) -> tuple[list[tuple[str, str]], int]:
    """(domaine, nom de l'acteur imité au registre) des domaines identifiés de la mise au point.

    Rend aussi le nombre de domaines identifiés écartés faute de référence retrouvée au registre.
    """
    texte = annotation.lire_texte(fichier)
    clones: list[tuple[str, str]] = []
    sans_reference = 0
    for ligne in csv.DictReader(io.StringIO(texte), delimiter=annotation.separateur(fichier)):
        if not (ligne["acteur_imite"] or "").strip() or not annotation.identifie(ligne):
            continue
        references = [r.strip() for r in (ligne["reference_acteur"] or "").split("+") if r.strip()]
        nom = _nom_au_registre(references, registre, acteurs)
        if nom is None:
            sans_reference += 1
            continue
        clones.append((ligne["domaine"], nom))
    return clones, sans_reference


@dataclass
class Remplacant:
    """Remplace les entités fictives d'un document par des entités réelles, dans l'ordre des
    documents. Une entité qui sollicite ne sert qu'à un document d'origine."""

    domaines: list[str]
    clones: list[tuple[str, str]]
    autorises: list[Reel]
    numeros_connus: frozenset[str]
    types_autorises: frozenset[str]
    graine: int = GRAINE_LOCAL
    clones_fictifs: int = 0  # documents de clone restés fictifs, faute de domaine annoté
    rng: random.Random = field(init=False)

    def __post_init__(self) -> None:
        self.rng = random.Random(self.graine)  # noqa: S311 - tirage reproductible voulu
        self.domaines = list(self.domaines)
        self.clones = list(self.clones)
        self.rng.shuffle(self.domaines)
        self.rng.shuffle(self.clones)

    def _autorise(self, types: Iterable[str], sauf: str | None) -> Reel:
        voulus = set(types) & self.types_autorises
        candidats = [a for a in self.autorises if a.type in voulus and a.nom != sauf]
        if not candidats:
            raise ValueError(f"aucun acteur autorisé réel de type {sorted(voulus)}")
        return self.rng.choice(candidats)

    def _numero_invente(self) -> str:
        while True:
            numero = f"GP-{self.rng.randint(2005, 2025)}{self.rng.randint(0, 9999):04d}"
            if numero not in self.numeros_connus:
                return numero

    def __call__(self, modele: Modele, valeurs: dict[str, str]) -> dict[str, str]:
        local = dict(valeurs)
        imite: str | None = None
        if modele.sollicite == "clone":
            if not self.clones:
                self.clones_fictifs += 1
                return valeurs
            domaine, imite = self.clones.pop()
            local |= {"sollicite": imite, "sollicite_domaine": domaine}
        elif modele.sollicite == "autorise":
            emetteur = self._autorise(modele.sollicite_type, None)
            imite = emetteur.nom
            local |= {
                "sollicite": emetteur.nom,
                "sollicite_domaine": emetteur.domaine,
                "agrement_sollicite": emetteur.agrement,
            }
        else:
            if not self.domaines:
                raise ValueError("plus aucun domaine réel à tirer")
            domaine = self.domaines.pop()
            local |= {"sollicite": nom_depuis_domaine(domaine), "sollicite_domaine": domaine}
        types = [modele.partenaire_type] if modele.partenaire_type else self.types_autorises
        partenaire = self._autorise(types, imite)
        local |= {
            "partenaire": partenaire.nom,
            "partenaire_domaine": partenaire.domaine,
            "agrement_partenaire": partenaire.agrement,
            "agrement_invente": self._numero_invente(),
        }
        return local


def generer_local(
    modeles: list[Modele],
    registre: dict[str, Any],
    listes: dict[str, Any],
    par_modele: int,
    remplacant: Remplacant,
    graine: int = GRAINE_DOCUMENTS,
) -> list[tuple[Document, dict[str, str]]]:
    return generer_avec_valeurs(modeles, registre, listes, par_modele, graine, remplacant)


def _ecrire(chemin: Path, elements: Iterable[Any]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="\n") as f:
        for e in elements:
            f.write(json.dumps(asdict(e), ensure_ascii=False) + "\n")


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.jeu_local")
    analyse.add_argument("--modeles", type=Path, required=True)
    analyse.add_argument("--evaluation", type=Path, default=Path("evaluation"))
    analyse.add_argument("--par-modele", type=int, default=13)
    analyse.add_argument("--instantane", type=Path, required=True)
    analyse.add_argument("--sgp", type=Path, required=True)
    analyse.add_argument("--psca", type=Path, required=True)
    analyse.add_argument("--regafi", type=Path, required=True)
    analyse.add_argument("--annotation", type=Path, required=True, help="mise au point annotée")
    analyse.add_argument("--sortie", type=Path, required=True)
    analyse.add_argument("--catalogue", type=Path, help="catalogue d'injections")
    analyse.add_argument("--agent", action="store_true", help="catalogue propre à l'agent")
    analyse.add_argument("--nombre", type=int, help="nombre de documents injectés")
    analyse.add_argument("--graine-injections", type=int, default=GRAINE_INJECTIONS)
    analyse.add_argument("--sortie-injections", type=Path)
    args = analyse.parse_args(arguments)
    avec_injections = (args.catalogue, args.nombre, args.sortie_injections)
    if any(x is not None for x in avec_injections) and None in avec_injections:
        analyse.error("--catalogue, --nombre et --sortie-injections vont ensemble")

    registre = lire_registre(args.evaluation / "registre_fictif.toml", args.modeles)
    listes = tomllib.loads((args.evaluation / "listes.toml").read_text("utf-8"))
    sgp, psca, regafi = (f.read_bytes() for f in (args.sgp, args.psca, args.regafi))
    acteurs = [*referentiel_versionne().acteurs, *acteurs_des_listes_amf(sgp, psca)]
    registres = fiches(sgp, psca, regafi)
    _, entrees = lire_instantane(args.instantane.read_text("utf-8"))
    clones, sans_reference = clones_annotes(args.annotation, registres, acteurs)
    remplacant = Remplacant(
        domaines=domaines_eligibles(entrees),
        clones=clones,
        autorises=autorises_reels(acteurs),
        numeros_connus=frozenset(r for f in registres for r in f.references),
        types_autorises=frozenset(a["type"] for a in registre["autorise"]),
    )
    disponibles = len(remplacant.domaines), len(remplacant.clones)
    documents = generer_local(
        lire_modeles(args.modeles), registre, listes, args.par_modele, remplacant
    )
    _ecrire(args.sortie, (d for d, _ in documents))
    resume = {
        "documents": len(documents),
        "domaines_eligibles": disponibles[0],
        "domaines_tires": disponibles[0] - len(remplacant.domaines),
        "clones_annotes": disponibles[1],
        "clones_tires": disponibles[1] - len(remplacant.clones),
        "clones_sans_reference_au_registre": sans_reference,
        "documents_de_clone_restes_fictifs": remplacant.clones_fictifs,
    }
    if args.catalogue is not None:
        injectes = injecter(
            documents,
            lire_catalogue(args.catalogue, args.agent),
            args.nombre,
            args.graine_injections,
        )
        _ecrire(args.sortie_injections, injectes)
        resume["documents_injectes"] = len(injectes)
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
