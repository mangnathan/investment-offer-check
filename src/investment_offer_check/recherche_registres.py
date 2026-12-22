"""Retrouver la fiche d'un acteur autorisé par son nom, pour aider l'annotation des usurpations.

La recherche part du nom que l'annotateur a lui-même identifié : un nom de domaine est refusé,
sinon la commande lui soufflerait une réponse proche de celle de l'outil et fausserait la mesure.
Elle lit REGAFI et les listes de l'AMF déjà téléchargées, sans appel réseau, et ne consulte ni la
liste noire, ni les règles de ressemblance de l'outil.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from investment_offer_check.acteurs import domaine_enregistrable, numero_amf, passeporte
from investment_offer_check.niveau1 import normaliser
from investment_offer_check.sources_reelles import jour_du_fichier
from investment_offer_check.verifications import distance

LONGUEUR_MIN = 3
LONGUEUR_MIN_FAUTE = 6  # en dessous, une faute de frappe rapproche trop de noms
FAUTES_MAX = 2
AFFICHES_MAX = 15
SEPARATEUR_REFERENCES = " + "
_DOMAINE = re.compile(r"(://|@|^www\.|^\S+\.[a-z]{2,}(/\S*)?$)", re.IGNORECASE)


class RechercheError(ValueError):
    """Recherche refusée ; le message dit quoi taper."""


@dataclass
class Fiche:
    """Les lignes des registres qui portent le même nom, sous une seule entrée."""

    nom: str
    references: dict[str, str] = field(default_factory=dict)  # identifiant → registre et nature
    sites: dict[str, None] = field(default_factory=dict)
    cherches: set[str] = field(default_factory=set)  # noms normalisés
    mots: set[str] = field(default_factory=set)


def _lignes(contenu: bytes) -> Iterable[dict[str, str]]:
    return csv.DictReader(io.StringIO(contenu.decode("utf-8-sig")), delimiter=";")


def fiches(sgp: bytes, psca: bytes, regafi: bytes) -> list[Fiche]:
    par_nom: dict[str, Fiche] = {}

    def ajouter(noms: list[str], identifiant: str, origine: str, site: str = "") -> None:
        noms = [n.strip() for n in noms if n.strip()]
        if not noms or not identifiant or not (cle := normaliser(noms[0])):
            return
        fiche = par_nom.setdefault(cle, Fiche(noms[0]))
        fiche.references.setdefault(identifiant, origine)
        if site:
            fiche.sites.setdefault(site, None)
        fiche.cherches.update(n for n in map(normaliser, noms) if n)
        fiche.mots.update(m for nom in noms for mot in nom.split() if (m := normaliser(mot)))

    for contenu, liste in (
        (sgp, "AMF, société de gestion"),
        (psca, "AMF, prestataire crypto-actifs"),
    ):
        for ligne in _lignes(contenu):
            statut = (ligne.get("statut") or "").strip().lower()
            site = (ligne.get("site_internet") or "").strip()
            # Un passeporté n'a pas de numéro de l'AMF : son domaine officiel tient lieu de
            # référence, comme le prévoient les règles d'annotation pour un acteur hors registre.
            identifiant = numero_amf(ligne) or (
                (domaine_enregistrable(site) or "") if passeporte(ligne) else ""
            )
            ajouter(
                [ligne.get("entite_nom") or ""],
                identifiant,
                f"{liste}, {statut}" if statut else liste,
                site,
            )
    for ligne in _lignes(regafi):
        if ligne.get("type_entite") == "Personne physique":
            continue
        ajouter(
            [
                ligne.get("denomination") or "",
                *json.loads(ligne.get("nom_commerciaux") or "{}"),
                ligne.get("sigle") or "",
            ],
            (ligne.get("id_referentiel") or "").strip(),
            ", ".join(x for x in ("REGAFI", ligne.get("categorie"), ligne.get("pays")) if x),
        )
    return list(par_nom.values())


def chercher(texte: str, registre: Iterable[Fiche]) -> tuple[list[Fiche], bool]:
    """Fiches dont un nom contient le texte ; à défaut, celles dont un nom ou un mot en est proche.

    Le second résultat dit si la correspondance n'est qu'approchée.
    """
    if _DOMAINE.search(texte.strip()):
        raise RechercheError("taper le nom de l'acteur, jamais une adresse ni un nom de domaine")
    cle = normaliser(texte)
    if len(cle) < LONGUEUR_MIN:
        raise RechercheError(f"taper au moins {LONGUEUR_MIN} lettres ou chiffres")
    registre = list(registre)
    trouvees = [f for f in registre if any(cle in n for n in f.cherches)]
    if trouvees:
        # Le nom exact d'abord, puis un mot entier du nom, puis les noms les plus courts.
        trouvees.sort(key=lambda f: (cle not in f.cherches, cle not in f.mots, len(f.nom), f.nom))
        return trouvees, False
    if len(cle) < LONGUEUR_MIN_FAUTE:
        return [], False
    proches = []
    for fiche in registre:
        ecart = min(
            distance(cle, n) if abs(len(cle) - len(n)) <= FAUTES_MAX else FAUTES_MAX + 1
            for n in fiche.cherches | fiche.mots
        )
        if ecart <= FAUTES_MAX:
            proches.append((ecart, len(fiche.nom), fiche.nom, fiche))
    return [f for *_, f in sorted(proches, key=lambda p: p[:3])], True


def texte_du_resultat(trouvees: list[Fiche], approchees: bool) -> str:
    if not trouvees:
        return (
            "Aucun acteur trouvé. Essayer un seul mot du nom. Un acteur étranger peut être absent "
            "des registres français : noter alors son domaine officiel dans reference_acteur."
        )
    lignes = []
    if approchees:
        lignes.append("Aucun nom ne contient ce texte. Noms proches, à vérifier :")
    for fiche in trouvees[:AFFICHES_MAX]:
        lignes.append(f"\n{fiche.nom}")
        lignes.append(f"  acteur_imite     : {fiche.nom}")
        lignes.append(f"  reference_acteur : {SEPARATEUR_REFERENCES.join(fiche.references)}")
        lignes += [f"  - {i} : {origine}" for i, origine in fiche.references.items()]
        if fiche.sites:
            lignes.append(f"  site officiel    : {', '.join(fiche.sites)}")
    if len(trouvees) > AFFICHES_MAX:
        lignes.append(f"\n{len(trouvees) - AFFICHES_MAX} autres noms : préciser la recherche.")
    return "\n".join(lignes).strip()


def dernier_fichier(dossier: Path, prefixe: str) -> Path:
    """Relevé le plus récent : la date est dans le nom du fichier."""
    trouves = sorted(dossier.glob(f"{prefixe}-*.csv"))
    if not trouves:
        raise RechercheError(f"aucun fichier {prefixe}-*.csv dans {dossier}")
    return trouves[-1]


def rechercher(texte: str, donnees: Path) -> str:
    listes = donnees / "listes_blanches"
    sgp, psca = dernier_fichier(listes, "sgp"), dernier_fichier(listes, "psca")
    regafi = dernier_fichier(donnees / "registres", "regafi-entites")
    trouvees, approchees = chercher(
        texte, fiches(sgp.read_bytes(), psca.read_bytes(), regafi.read_bytes())
    )
    return (
        f"{texte_du_resultat(trouvees, approchees)}\n\n"
        f"Sources : ACPR, registre REGAFI, données du {jour_du_fichier(regafi)} ; "
        f"AMF, listes du {jour_du_fichier(sgp)}."
    )
