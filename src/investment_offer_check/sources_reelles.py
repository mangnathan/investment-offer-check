"""Sources réelles des vérifications, lues dans les données déjà collectées ; aucun appel réseau.

- Liste noire : un instantané de la liste de l'AMF écrit par la collecte. Seuls les domaines
  propres à une entité sont gardés, avec leur première date d'inscription, et seulement ceux
  inscrits au plus tard le jour de l'analyse : une analyse datée du passé ne voit pas les
  inscriptions postérieures. Une inscription retirée avant la date de l'instantané lui échappe.
- Acteurs autorisés : le référentiel versionné des domaines officiels, plus, si elles sont
  fournies, les listes des sociétés de gestion et des prestataires en crypto-actifs de l'AMF,
  lues au lancement et jamais versionnées.
- Noms d'acteurs autorisés, pour le niveau 1 : si elle est fournie, une extraction de REGAFI
  (personnes morales seulement), lue au lancement et jamais versionnée.
- Ancienneté des domaines : les relevés de la collecte. La date de création publiée par le
  registre (RDAP) prime ; à défaut, la date du premier certificat connu (crt.sh), présentée comme
  telle. Une date postérieure au jour de l'analyse est ignorée.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from investment_offer_check.acteurs import (
    Acteur,
    acteurs_des_listes_amf,
    noms_des_listes_amf,
    referentiel_versionne,
)
from investment_offer_check.liste_amf import Entree, lire_instantane
from investment_offer_check.plateformes import Genre
from investment_offer_check.verifications import AutoriseRef, Sources

_DATE_FICHIER = re.compile(r"(\d{4}-\d{2}-\d{2})")


def liste_noire(entrees: Iterable[Entree], jusqu_au: dt.date) -> dict[str, dt.date]:
    inscrits: dict[str, dt.date] = {}
    for entree in entrees:
        date = dt.date.fromisoformat(entree.date_inscription)
        if entree.genre != Genre.DOMAINE.value or date > jusqu_au:
            continue
        if entree.nom not in inscrits or date < inscrits[entree.nom]:
            inscrits[entree.nom] = date
    return inscrits


def _date(valeur: Any) -> dt.date | None:
    if not isinstance(valeur, str) or len(valeur) < 10:
        return None
    try:
        return dt.date.fromisoformat(valeur[:10])
    except ValueError:
        return None


def anciennetes(
    lignes: Iterable[dict[str, Any]], jusqu_au: dt.date
) -> tuple[dict[str, dt.date], dict[str, dt.date]]:
    """Dates de création (RDAP) et, pour les autres domaines, dates du premier certificat."""
    creation: dict[str, dt.date] = {}
    certificat: dict[str, dt.date] = {}
    for ligne in lignes:
        domaine = ligne["domaine"]
        cree = _date(ligne.get("rdap", {}).get("creation"))
        premier = _date(ligne.get("crt", {}).get("premier"))
        if cree and cree <= jusqu_au:
            creation[domaine] = cree
        elif premier and premier <= jusqu_au:
            certificat[domaine] = premier
    for domaine in creation:
        certificat.pop(domaine, None)
    return creation, certificat


def autorises(acteurs: Iterable[Acteur]) -> tuple[AutoriseRef, ...]:
    return tuple(
        AutoriseRef(
            nom=a.nom,
            type=a.type,
            domaines=tuple(d.nom for d in a.domaines),
            marques=a.marques,
            agrements=(a.reference,) if a.reference else (),
        )
        for a in acteurs
    )


def noms_regafi(contenu: bytes) -> tuple[str, ...]:
    """Dénominations, noms commerciaux et sigles d'une extraction de REGAFI.

    L'extraction ne contient déjà que des personnes morales ; une ligne de personne physique
    serait écartée dès la lecture (cadrage, section 6).
    """
    noms: dict[str, None] = {}
    for ligne in csv.DictReader(io.StringIO(contenu.decode("utf-8-sig")), delimiter=";"):
        if ligne.get("type_entite") == "Personne physique":
            continue
        commerciaux = json.loads(ligne.get("nom_commerciaux") or "{}")
        for nom in [ligne.get("denomination") or "", *commerciaux, ligne.get("sigle") or ""]:
            if nom.strip():
                noms.setdefault(nom.strip(), None)
    return tuple(noms)


def jour_du_fichier(chemin: Path) -> str:
    trouve = _DATE_FICHIER.search(chemin.name)
    return (
        dt.date.fromisoformat(trouve.group(1)).strftime("%d/%m/%Y") if trouve else "date inconnue"
    )


def charger(
    date_analyse: dt.date,
    instantane: Path,
    releves: Sequence[Path] = (),
    sgp: Path | None = None,
    psca: Path | None = None,
    regafi: Path | None = None,
) -> Sources:
    meta, entrees = lire_instantane(instantane.read_text("utf-8"))
    referentiel = referentiel_versionne()
    acteurs = list(referentiel.acteurs)
    noms: list[tuple[str, str]] = []
    source_autorises = f"référentiel des domaines officiels, version {referentiel.version}"
    if sgp is not None and psca is not None:
        acteurs += acteurs_des_listes_amf(sgp.read_bytes(), psca.read_bytes())
        source_listes = (
            "listes des sociétés de gestion et des prestataires en crypto-actifs de l'AMF "
            f"du {jour_du_fichier(sgp)}"
        )
        noms += [
            (n, source_listes) for n in noms_des_listes_amf(sgp.read_bytes(), psca.read_bytes())
        ]
        source_autorises += (
            ", et listes des sociétés de gestion et des prestataires en crypto-actifs de l'AMF "
            f"du {jour_du_fichier(sgp)}"
        )
    lignes = [
        json.loads(texte)
        for chemin in releves
        for texte in chemin.read_text("utf-8").splitlines()
        if texte.strip()
    ]
    creation, certificat = anciennetes(lignes, date_analyse)
    if regafi is not None:
        source_regafi = f"ACPR, registre REGAFI, données du {jour_du_fichier(regafi)}"
        noms += [(n, source_regafi) for n in noms_regafi(regafi.read_bytes())]
    collecte = dt.date.fromisoformat(str(meta["date_collecte"])[:10])
    return Sources(
        date_analyse=date_analyse,
        liste_noire=liste_noire(entrees, date_analyse),
        source_liste_noire=f"liste noire de l'AMF (data.gouv.fr), relevée le {collecte:%d/%m/%Y}",
        autorises=autorises(acteurs),
        source_autorises=source_autorises,
        creation=creation,
        source_creation="registre du domaine (RDAP), relevé de la collecte",
        premier_certificat=certificat,
        source_certificat="journal public des certificats (crt.sh), relevé de la collecte",
        noms_registres=tuple(noms),
    )
