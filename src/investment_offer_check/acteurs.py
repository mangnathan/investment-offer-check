"""Acteurs autorisés et leurs domaines officiels, référence pour reconnaître un clone.

Deux sources :
- acteurs_officiels.toml, versionné : une trentaine d'acteurs sans site dans les listes de
  l'AMF (banques, assureurs, néobanques, acteurs étrangers) et les régulateurs, chacun avec ses
  sources et son statut de vérification (méthode : docs/acteurs-officiels.md) ;
- les listes de l'AMF des sociétés de gestion et des prestataires sur crypto-actifs, sous Licence
  Ouverte 2.0, téléchargées et lues à l'exécution, jamais recopiées dans le dépôt.
"""

from __future__ import annotations

import csv
import io
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from investment_offer_check.noms import NomInvalideError, liste_des_suffixes, normaliser_hote
from investment_offer_check.verifications import aplatir, etiquette

STATUTS = frozenset(
    {
        "recoupé par SIREN",
        "recoupé par le nom",
        "Wikidata seulement",
        "à vérifier",
        "liste de l'AMF",
    }
)
TYPES = frozenset(
    {
        "banque",
        "assureur",
        "société de gestion",
        "prestataire crypto-actifs",
        "autre acteur financier",
        "régulateur",
    }
)

# Marques des listes de l'AMF qui ne sont pas cherchées à l'intérieur d'un domaine, parce qu'un
# site de placement peut les contenir sans viser cet acteur. Un domaine identique, ou presque, au
# domaine officiel reste signalé (docs/acteurs-officiels.md, « Marques des listes de l'AMF »).
MARQUES_COURANTES = frozenset(
    {
        # Mots du dictionnaire ou du métier.
        "capitalcroissance",
        "circle",
        "conquest",
        "conservateur",
        "crypto",
        "fundpartner",
        "initiativefinance",
        "intergestion",
        "meanings",
        "newfund",
        "nextstage",
        "pristine",
        "raise",
        "regular",
        "shares",
        "singular",
        "vivid",
        # Morceaux de mots courants.
        "althe",  # wealthedge
        "ambra",  # chambray
        "ardian",  # guardian
        "argos",  # cargos
        "aster",  # master
        "cerea",  # céréales
        "fluence",  # influence
        "merge",  # émergence
        "moneta",  # monétaire
        "perial",  # impérial
        "relai",  # relais
        "slate",  # translate
        # Assemblages dus au hasard : la fin d'un mot suivie d'un mot du métier.
        "21invest",  # 2021-invest
        "agestion",  # alpha-gestion
        "alphacap",  # alpha-capital
        "comgest",  # telecom-gestion
        "domfinance",  # freedom-finance
        "equigest",  # equi-gestion
        "fondinvest",  # fond-investissement
        "gocapital",  # indigo-capital
        "hicapital",  # delphi-capital
        "ideam",  # idea-management
        "ltcapital",  # volt-capital
        "mcapital",  # premium-capital
    }
)


@dataclass(frozen=True)
class Domaine:
    nom: str
    statut: str


@dataclass(frozen=True)
class Acteur:
    nom: str
    type: str
    domaines: tuple[Domaine, ...]
    marques: tuple[str, ...]
    reference: str  # identifiant REGAFI ou numéro de l'AMF


@dataclass(frozen=True)
class Referentiel:
    version: str
    source_registre: str
    acteurs: tuple[Acteur, ...]


def domaine_enregistrable(site: str) -> str | None:
    """Domaine enregistrable d'un site tel qu'écrit dans une liste ; None s'il est inutilisable."""
    try:
        return liste_des_suffixes().domaine_enregistrable(normaliser_hote(site))
    except NomInvalideError:
        return None


@cache
def referentiel_versionne() -> Referentiel:
    texte = (files("investment_offer_check") / "acteurs_officiels.toml").read_text("utf-8")
    d = tomllib.loads(texte)
    acteurs = [
        Acteur(
            nom=a["nom"],
            type=a["type"],
            domaines=tuple(Domaine(x["nom"], x["statut"]) for x in a["domaine"]),
            marques=tuple(a["marques"]),
            reference=a["reference_regafi"],
        )
        for a in d["acteur"]
    ]
    acteurs += [
        Acteur(
            nom=r["nom"],
            type="régulateur",
            domaines=(Domaine(r["domaine"], "recoupé par le nom"),),
            marques=tuple(r["marques"]),
            reference="",
        )
        for r in d["regulateur"]
    ]
    return Referentiel(d["version"], d["source_registre"], tuple(acteurs))


def _lignes(contenu: bytes) -> Iterable[dict[str, str]]:
    return csv.DictReader(io.StringIO(contenu.decode("utf-8-sig")), delimiter=";")


def noms_des_listes_amf(sgp: bytes, psca: bytes) -> tuple[str, ...]:
    """Noms de toutes les entités des deux listes, avec ou sans site, pour le niveau 1."""
    noms: dict[str, None] = {}
    for contenu in (sgp, psca):
        for ligne in _lignes(contenu):
            if nom := (ligne.get("entite_nom") or "").strip():
                noms.setdefault(nom, None)
    return tuple(noms)


def passeporte(ligne: dict[str, str]) -> bool:
    """Prestataire autorisé dans un autre pays européen : l'AMF range les 173 sociétés de ce
    cas sous le même « numéro », « N/A - Passeport », qui n'en est pas un."""
    return (ligne.get("no_amf") or "").strip().upper().startswith("N/A")


def numero_amf(ligne: dict[str, str]) -> str:
    """Numéro de l'AMF d'une ligne, vide pour un prestataire passeporté."""
    return "" if passeporte(ligne) else (ligne.get("no_amf") or "").strip()


def acteurs_des_listes_amf(
    sgp: bytes, psca: bytes, *, passeports_par_nom: bool = True
) -> list[Acteur]:
    """Une entrée par entité ayant un site utilisable ; les lignes répétées par activité sont
    fusionnées sur le numéro de l'AMF, et celles d'un prestataire passeporté sur son nom, sans
    numéro. La marque est la partie propre du domaine officiel.

    passeports_par_nom=False relit les listes comme avant le 22 décembre 2026, où tous les
    passeportés étaient fusionnés en un seul acteur : seul le tirage des fausses alertes de mise
    au point, fait le 9 décembre, s'en sert, pour rester identique (cadrage, section 8).
    """
    acteurs: dict[str, Acteur] = {}
    for contenu, type_acteur in ((sgp, "société de gestion"), (psca, "prestataire crypto-actifs")):
        for ligne in _lignes(contenu):
            nom = (ligne.get("entite_nom") or "").strip()
            if passeports_par_nom and passeporte(ligne):
                numero, cle = "", ("passeport:" + nom.casefold() if nom else "")
            else:
                numero = cle = (ligne.get("no_amf") or "").strip()
            domaine = domaine_enregistrable(ligne.get("site_internet") or "")
            if not cle or not domaine or cle in acteurs:
                continue
            marque = aplatir(etiquette(domaine))
            acteurs[cle] = Acteur(
                nom=nom,
                type=type_acteur,
                domaines=(Domaine(domaine, "liste de l'AMF"),),
                marques=() if marque in MARQUES_COURANTES else (marque,),
                reference=numero,
            )
    return list(acteurs.values())
