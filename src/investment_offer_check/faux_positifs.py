"""Fausses alertes sur des acteurs autorisés, aux niveaux 1 et 2 ; aucun appel réseau.

Règle écrite dans le cadrage (section 8, « Fausses alertes sur les acteurs autorisés ») avant ce
code. Chaque acteur tiré est traité comme l'entité qui sollicite le client : au niveau 1 son nom,
au niveau 2 son nom et ses domaines officiels. Les listes d'acteurs tirés et les résultats acteur
par acteur portent sur des registres réels : ils restent en local, jamais publiés.

python -m investment_offer_check.faux_positifs --jeu mise-au-point
    --instantane F --date-analyse J --sgp F --psca F --regafi F
La liste du test n'est produite qu'avec --mesure-finale, après le gel de l'outil.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import io
import json
import random
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from investment_offer_check.acteurs import Acteur, acteurs_des_listes_amf, referentiel_versionne
from investment_offer_check.correction import wilson
from investment_offer_check.extraction_llm import EntiteExtraite, Extraction
from investment_offer_check.fiche import etablir
from investment_offer_check.niveau1 import Index, analyser, normaliser
from investment_offer_check.verifications import Sources

GRAINE = 20261209
CATEGORIES_ECARTEES = frozenset({"Agent PSP", "Changeur manuel"})
REFERENTIEL, AMF, REGAFI = "référentiel fait à la main", "listes de l'AMF", "REGAFI"
# Nombre d'acteurs par groupe ; None : tout le groupe.
COMPOSITION: dict[str, dict[str, int | None]] = {
    "mise-au-point": {REFERENTIEL: None, AMF: 21, REGAFI: 50},
    "test": {REFERENTIEL: 0, AMF: 150, REGAFI: 150},
}


@dataclass(frozen=True)
class ActeurTire:
    groupe: str
    identifiant: str
    nom: str
    domaines: tuple[str, ...]


def _depuis(acteur: Acteur, groupe: str) -> ActeurTire:
    return ActeurTire(
        groupe, acteur.reference or acteur.nom, acteur.nom, tuple(d.nom for d in acteur.domaines)
    )


def _ecartee(categorie: str) -> bool:
    """Ligne dont toutes les catégories sont celles d'un agent de paiement ou d'un changeur."""
    return set(c.strip() for c in categorie.split(",")) <= CATEGORIES_ECARTEES


def populations(
    referentiel: Sequence[Acteur], amf: Sequence[Acteur], regafi: bytes
) -> dict[str, list[ActeurTire]]:
    faits_main = [_depuis(a, REFERENTIEL) for a in referentiel if a.type != "régulateur"]
    domaines_main = {d for a in faits_main for d in a.domaines}
    avec_site = [_depuis(a, AMF) for a in amf if not {d.nom for d in a.domaines} & domaines_main]
    deja = {normaliser(a.nom) for a in faits_main + avec_site}
    registre = []
    for ligne in csv.DictReader(io.StringIO(regafi.decode("utf-8-sig")), delimiter=";"):
        nom = (ligne.get("denomination") or "").strip()
        if (
            ligne.get("type_entite") == "Personne physique"
            or _ecartee(ligne.get("categorie") or "")
            or not nom
            or normaliser(nom) in deja
        ):
            continue
        registre.append(ActeurTire(REGAFI, ligne["id_referentiel"], nom, ()))
    return {REFERENTIEL: faits_main, AMF: avec_site, REGAFI: registre}


def _ordre(identifiant: str) -> tuple[int, str]:
    return (int(identifiant), "") if identifiant.isdigit() else (0, identifiant)


def _melanges(acteurs: Sequence[ActeurTire]) -> list[ActeurTire]:
    rang = sorted(acteurs, key=lambda a: _ordre(a.identifiant))
    random.Random(GRAINE).shuffle(rang)  # noqa: S311 - tirage reproductible, pas un secret
    return rang


def tirer(
    groupes: dict[str, list[ActeurTire]],
    jeu: str,
    deja_tires: Sequence[ActeurTire] = (),
) -> list[ActeurTire]:
    """Premiers acteurs de chaque groupe, une fois retirés ceux d'un tirage antérieur.

    Le test retire les acteurs de la mise au point : les deux jeux n'ont aucun acteur commun.
    """
    exclus = {(a.groupe, a.identifiant) for a in deja_tires}
    tires: list[ActeurTire] = []
    for groupe, acteurs in groupes.items():
        rang = _melanges([a for a in acteurs if (groupe, a.identifiant) not in exclus])
        nombre = COMPOSITION[jeu][groupe]
        fin = len(rang) if nombre is None else nombre
        if fin > len(rang):
            raise ValueError(f"{groupe} : {len(rang)} acteurs, {fin} demandés")
        tires += rang[:fin]
    return tires


def tirage(
    jeu: str, referentiel: Sequence[Acteur], sgp: bytes, psca: bytes, regafi: bytes
) -> tuple[list[ActeurTire], dict[str, list[ActeurTire]]]:
    """Acteurs tirés pour un jeu, et populations où le tirage est fait (cadrage, section 8).

    La mise au point est celle du 9 décembre 2026, tirée dans les listes lues comme ce jour-là ;
    le test est tiré dans les populations corrigées le 22 décembre 2026, sans elle.
    """
    du_9_decembre = populations(
        referentiel, acteurs_des_listes_amf(sgp, psca, passeports_par_nom=False), regafi
    )
    mise_au_point = tirer(du_9_decembre, "mise-au-point")
    if jeu == "mise-au-point":
        return mise_au_point, du_9_decembre
    corrigees = populations(referentiel, acteurs_des_listes_amf(sgp, psca), regafi)
    return tirer(corrigees, jeu, mise_au_point), corrigees


@dataclass(frozen=True)
class Resultat:
    acteur: ActeurTire
    alerte_niveau1: bool
    alerte_niveau2: bool
    constats_niveau2: tuple[str, ...]


def mesurer(acteurs: Sequence[ActeurTire], sources: Sources) -> list[Resultat]:
    index = Index.construire(sources)
    resultats = []
    for acteur in acteurs:
        entite = EntiteExtraite(acteur.nom, "sollicite", acteur.domaines, (), (), "")
        fiche = etablir(Extraction(entites=[entite]), sources)
        resultats.append(
            Resultat(
                acteur,
                analyser(acteur.nom, sources, index).alerte,
                fiche.a_examiner,
                tuple(c.texte for e in fiche.entites for c in e.constats if c.signal),
            )
        )
    return resultats


def bilan(resultats: Sequence[Resultat]) -> dict[str, object]:
    n = len(resultats)
    sortie: dict[str, object] = {"acteurs": n}
    for niveau in ("niveau1", "niveau2"):
        alertes = sum(getattr(r, f"alerte_{niveau}") for r in resultats)
        sortie[niveau] = {
            "fausses_alertes": alertes,
            "borne_haute": round(wilson(alertes, n)[1], 4),
        }
    sortie["par_groupe"] = {
        g: {
            "acteurs": sum(r.acteur.groupe == g for r in resultats),
            "niveau1": sum(r.alerte_niveau1 for r in resultats if r.acteur.groupe == g),
            "niveau2": sum(r.alerte_niveau2 for r in resultats if r.acteur.groupe == g),
        }
        for g in (REFERENTIEL, AMF, REGAFI)
    }
    return sortie


def main(arguments: list[str] | None = None) -> int:
    from investment_offer_check import sources_reelles

    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.faux_positifs")
    analyse.add_argument("--jeu", choices=sorted(COMPOSITION), required=True)
    analyse.add_argument("--mesure-finale", action="store_true", help="requis pour le test")
    analyse.add_argument("--instantane", type=Path, required=True)
    analyse.add_argument("--date-analyse", required=True)
    analyse.add_argument("--sgp", type=Path, required=True)
    analyse.add_argument("--psca", type=Path, required=True)
    analyse.add_argument("--regafi", type=Path, required=True)
    analyse.add_argument("--sortie", type=Path, default=Path("data") / "faux-positifs")
    args = analyse.parse_args(arguments)
    if args.jeu == "test" and not args.mesure_finale:
        raise SystemExit("le jeu de test n'est tiré qu'à la mesure finale (--mesure-finale)")

    sources = sources_reelles.charger(
        dt.date.fromisoformat(args.date_analyse),
        args.instantane,
        sgp=args.sgp,
        psca=args.psca,
        regafi=args.regafi,
    )
    tires, groupes = tirage(
        args.jeu,
        referentiel_versionne().acteurs,
        args.sgp.read_bytes(),
        args.psca.read_bytes(),
        args.regafi.read_bytes(),
    )
    resultats = mesurer(tires, sources)
    resume = {
        "jeu": args.jeu,
        "graine": GRAINE,
        "populations": {g: len(a) for g, a in groupes.items()},
        "date_analyse": args.date_analyse,
        **bilan(resultats),
    }
    args.sortie.mkdir(parents=True, exist_ok=True)
    with (args.sortie / f"acteurs-{args.jeu}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in resultats:
            f.write(json.dumps(dataclasses.asdict(r), ensure_ascii=False) + "\n")
    (args.sortie / f"bilan-{args.jeu}.json").write_text(
        json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(resume, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
