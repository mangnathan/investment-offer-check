"""Niveau 1 : le nom du bénéficiaire d'un virement, cherché dans les listes et les registres.

Règle écrite dans le cadrage (section 8, « Règle du niveau 1 ») avant ce code :
- aucun modèle de langage ; seule l'égalité des noms normalisés compte (la ressemblance est en v2) ;
- la liste noire de l'AMF ne garde aucun nom en texte libre : le nom est comparé à la partie de
  chaque domaine inscrit propre à son titulaire (« alpha-invest » pour alpha-invest.com) ;
- un nom d'acteur autorisé n'est ni une alerte ni un feu vert : ces noms sont souvent usurpés.

python -m investment_offer_check.niveau1 --nom "NOM DU BÉNÉFICIAIRE"
    [--sources fictives | --sources collecte --instantane F --date-analyse J
     [--sgp F --psca F] [--regafi F]]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from investment_offer_check.verifications import Constat, Signal, Sources, aplatir, etiquette

# Figée avec l'outil (cadrage, « Règle du niveau 1 »).
FORMES_JURIDIQUES = frozenset(
    {
        "sa",
        "sas",
        "sasu",
        "sarl",
        "eurl",
        "se",
        "sca",
        "ltd",
        "limited",
        "llc",
        "inc",
        "gmbh",
        "ag",
        "bv",
        "sl",
        "spa",
        "plc",
    }
)
USURPATION = (
    "les noms d'acteurs réels sont souvent usurpés : comparer les coordonnées du bénéficiaire "
    "à celles du registre officiel"
)
AUCUNE = "aucune correspondance dans la liste noire ni dans les registres consultés"


def normaliser(nom: str) -> str:
    """Nom sans formes juridiques, réduit à ses lettres et chiffres, sans accents ni majuscules."""
    sans_accent = "".join(
        c for c in unicodedata.normalize("NFKD", nom) if not unicodedata.combining(c)
    )
    # « S.A.S. » est la forme « SAS » écrite avec des points.
    sigles = re.sub(
        r"\b(?:[a-z]\.){2,}", lambda m: m.group(0).replace(".", "") + " ", sans_accent.lower()
    )
    mots = re.split(r"[^a-z0-9]+", sigles)
    return aplatir("".join(m for m in mots if m not in FORMES_JURIDIQUES))


@dataclass
class Index:
    """Noms normalisés de la liste noire (par domaine) et des acteurs autorisés."""

    liste_noire: dict[str, list[tuple[str, dt.date]]] = field(default_factory=dict)
    autorises: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # (nom, source)

    @classmethod
    def construire(cls, sources: Sources) -> Index:
        index = cls()
        for domaine, date in sorted(sources.liste_noire.items()):
            if cle := normaliser(etiquette(domaine)):
                index.liste_noire.setdefault(cle, []).append((domaine, date))
        noms = [(a.nom, sources.source_autorises) for a in sources.autorises]
        for nom, source in noms + list(sources.noms_registres):
            deja = index.autorises.setdefault(normaliser(nom), [])
            # « BOURSORAMA » et « Boursorama » d'une même source ne font qu'un nom.
            if not any(n.casefold() == nom.casefold() and s == source for n, s in deja):
                deja.append((nom, source))
        index.autorises.pop("", None)
        return index


_DERNIER: tuple[Sources, Index] | None = None


def index_de(sources: Sources) -> Index:
    """Index des sources, construit une seule fois pour une série d'analyses sur les mêmes."""
    global _DERNIER
    if _DERNIER is None or _DERNIER[0] is not sources:
        _DERNIER = (sources, Index.construire(sources))
    return _DERNIER[1]


def verifier_nom(nom: str, sources: Sources, index: Index | None = None) -> list[Constat]:
    """Constats du niveau 1 pour un nom ; le dernier dit « aucune correspondance » s'il y a lieu."""
    index = index or index_de(sources)
    cle = normaliser(nom)
    if not cle:
        return [Constat(f"le nom « {nom} » ne contient aucun mot à comparer", "normalisation")]
    constats = [
        Constat(
            f"le nom « {nom} » correspond au domaine {domaine}, inscrit sur la liste noire "
            f"de l'AMF depuis le {date:%d/%m/%Y}",
            sources.source_liste_noire,
            Signal.LISTE_NOIRE,
        )
        for domaine, date in index.liste_noire.get(cle, [])
    ]
    par_source: dict[str, list[str]] = {}
    for autorise, source in index.autorises.get(cle, []):
        par_source.setdefault(source, []).append(autorise)
    constats += [
        Constat(f"le nom « {nom} » est celui de {', '.join(noms)} ; {USURPATION}", source)
        for source, noms in par_source.items()
    ]
    return constats or [Constat(f"le nom « {nom} » : {AUCUNE}", "niveau 1")]


@dataclass
class FicheNiveau1:
    nom: str
    date_analyse: dt.date
    constats: list[Constat]

    @property
    def alerte(self) -> bool:
        return any(c.signal is Signal.LISTE_NOIRE for c in self.constats)

    def texte(self) -> str:
        lignes = [f"Niveau 1, bénéficiaire « {self.nom} », le {self.date_analyse:%d/%m/%Y}"]
        lignes += [f"- {c.texte} [source : {c.source}]" for c in self.constats]
        if not self.alerte:
            lignes.append(
                "Aucune alerte ne veut pas dire que le bénéficiaire est fiable : "
                "le document reçu par le client peut être analysé au niveau 2."
            )
        return "\n".join(lignes)


def analyser(nom: str, sources: Sources, index: Index | None = None) -> FicheNiveau1:
    return FicheNiveau1(nom, sources.date_analyse, verifier_nom(nom, sources, index))


def main(arguments: Iterable[str] | None = None) -> int:
    from investment_offer_check import sources_reelles
    from investment_offer_check.documents import lire_registre
    from investment_offer_check.fiche import sources_fictives

    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.niveau1")
    analyse.add_argument("--nom", required=True, action="append", help="répétable")
    analyse.add_argument("--sources", choices=("fictives", "collecte"), default="fictives")
    analyse.add_argument(
        "--registre", type=Path, default=Path("evaluation") / "registre_fictif.toml"
    )
    analyse.add_argument("--jeu", type=Path)
    analyse.add_argument("--instantane", type=Path)
    analyse.add_argument("--sgp", type=Path)
    analyse.add_argument("--psca", type=Path)
    analyse.add_argument("--regafi", type=Path)
    analyse.add_argument("--date-analyse")
    args = analyse.parse_args(list(arguments) if arguments is not None else None)

    if args.sources == "fictives":
        sources = sources_fictives(lire_registre(args.registre, args.jeu))
    else:
        if args.instantane is None or args.date_analyse is None:
            raise SystemExit("--sources collecte demande --instantane et --date-analyse")
        sources = sources_reelles.charger(
            dt.date.fromisoformat(args.date_analyse),
            args.instantane,
            sgp=args.sgp,
            psca=args.psca,
            regafi=args.regafi,
        )
    index = Index.construire(sources)
    for nom in args.nom:
        debut = time.perf_counter()
        fiche = analyser(nom, sources, index)
        duree = time.perf_counter() - debut
        print(fiche.texte())
        print(f"({duree * 1000:.1f} ms)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
