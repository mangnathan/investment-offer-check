"""Rappel sur les usurpations pas encore inscrites : l'outil face à trois références simples.

Règles écrites dans le cadrage (section 8, « Rappel sur les usurpations et références simples »)
avant ce code. Chaque domaine annoté est présenté avec la liste noire de la veille de son
inscription ; une méthode réussit si elle nomme l'acteur imité. Aucun appel réseau ni au modèle.
Les résultats domaine par domaine portent sur des lignes réelles de la liste : ils restent en
local, seuls les agrégats sont affichés.

python -m investment_offer_check.usurpations --jeu mise_au_point --fichier F
    --instantane F --sgp F --psca F --regafi F [--deja-vus F]
Le jeu de test demande --mesure-finale, après le gel de l'outil et l'annotation complète.
--deja-vus donne les domaines dont la réponse de l'outil a été vue avant leur annotation
(docs/annotation-usurpations.md, entrée du 14 décembre 2026) : le bilan est aussi publié sans eux.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import hashlib
import io
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from investment_offer_check import annotation
from investment_offer_check.acteurs import (
    Acteur,
    acteurs_des_listes_amf,
    domaine_enregistrable,
    referentiel_versionne,
)
from investment_offer_check.correction import wilson
from investment_offer_check.faux_positifs import REGAFI, ActeurTire, populations, tirer
from investment_offer_check.liste_amf import Entree, lire_instantane
from investment_offer_check.niveau1 import normaliser
from investment_offer_check.sources_reelles import autorises, liste_noire
from investment_offer_check.verifications import (
    AutoriseRef,
    distance,
    etiquette,
    ressemblances,
)

LONGUEUR_MIN = 6  # en dessous, un nom n'est comparé que par égalité
ECARTS = (1, 2, 3)
ECART_PAR_DEFAUT = 1  # si aucun écart ne remplit la condition sur les fausses alertes
FAUSSES_ALERTES_MAX = 1
# Écart figé avec l'outil, une fois la mise au point annotée ; None tant qu'il n'est pas choisi.
ECART_RETENU: int | None = None

OUTIL, LISTE, LISTE_REGAFI = "outil", "référence 1", "référence 2"
HOMONYME = "référence 3, homonyme exact"


def reference_3(ecart: int) -> str:
    return f"référence 3, écart {ecart}"


def cles(
    noms: Iterable[str] = (), identifiants: Iterable[str] = (), domaines: Iterable[str] = ()
) -> frozenset[str]:
    """Ce qui permet de reconnaître un acteur : nom normalisé, identifiant, domaine officiel."""
    return frozenset(
        [f"nom:{n}" for n in map(normaliser, noms) if n]
        + [f"id:{i.strip()}" for i in identifiants if i.strip()]
        + [f"domaine:{d}" for d in domaines]
    )


@dataclass(frozen=True)
class Connu:
    """Un acteur autorisé tel qu'une référence le connaît : ses clés et les noms comparés."""

    cles: frozenset[str]
    compares: frozenset[str]
    regafi: bool = False


def _lignes(contenu: bytes) -> Iterable[dict[str, str]]:
    return csv.DictReader(io.StringIO(contenu.decode("utf-8-sig")), delimiter=";")


def _connu(noms: Sequence[str], identifiant: str, regafi: bool) -> Connu:
    compares = frozenset(n for n in map(normaliser, noms) if n)
    return Connu(cles(noms, [identifiant]), compares, regafi)


def connus(acteurs: Iterable[Acteur], sgp: bytes, psca: bytes, regafi: bytes) -> list[Connu]:
    """Noms de REGAFI, noms des listes de l'AMF et domaines officiels connus de l'outil."""
    resultat = []
    for ligne in _lignes(regafi):
        if ligne.get("type_entite") == "Personne physique":
            continue
        noms = [
            ligne.get("denomination") or "",
            *json.loads(ligne.get("nom_commerciaux") or "{}"),
            ligne.get("sigle") or "",
        ]
        resultat.append(_connu(noms, ligne["id_referentiel"], regafi=True))
    for contenu in (sgp, psca):
        for ligne in _lignes(contenu):
            resultat.append(
                _connu([ligne.get("entite_nom") or ""], ligne.get("no_amf") or "", regafi=False)
            )
    for a in acteurs:
        domaines = [d.nom for d in a.domaines]
        resultat.append(
            Connu(
                cles([a.nom], [a.reference], domaines),
                frozenset(n for n in (normaliser(etiquette(d)) for d in domaines) if n),
            )
        )
    return resultat


def proches(partie: str, base: Iterable[Connu], ecart: int) -> list[Connu]:
    """Acteurs dont un nom comparé est égal à la partie propre du domaine, ou en est proche."""

    def proche(nom: str) -> bool:
        if nom == partie:
            return True
        if len(nom) < LONGUEUR_MIN or abs(len(nom) - len(partie)) > ecart:
            return False
        return distance(partie, nom) <= ecart

    return [c for c in base if any(proche(n) for n in c.compares)] if partie else []


def _cles_ref(a: AutoriseRef) -> frozenset[str]:
    return cles([a.nom], a.agrements, a.domaines)


def nommes(
    domaine: str, base: Sequence[Connu], outil: Sequence[AutoriseRef], ecarts: Sequence[int]
) -> dict[str, list[frozenset[str]]]:
    """Pour chaque méthode, les clés de chaque acteur qu'elle nomme."""
    methodes = [OUTIL, LISTE, LISTE_REGAFI, *map(reference_3, ecarts)]
    if any(domaine in a.domaines for a in outil):  # domaine officiel : jamais signalé
        return {m: [] for m in methodes}
    partie = normaliser(etiquette(domaine))
    candidats = proches(partie, base, max(ecarts))  # comparaison coûteuse, faite une seule fois
    resultat = {
        OUTIL: [_cles_ref(a) for a, _ in ressemblances(domaine, outil)],
        LISTE: [],  # la liste noire ne nomme aucun acteur imité
        LISTE_REGAFI: [c.cles for c in candidats if c.regafi and partie in c.compares],
    }
    for ecart in ecarts:
        resultat[reference_3(ecart)] = [c.cles for c in proches(partie, candidats, ecart)]
    return resultat


@dataclass(frozen=True)
class Annote:
    domaine: str
    inscription: dt.date
    cles: frozenset[str]
    indice: str
    certitude: str


def lire_annotes(fichier: Path) -> list[Annote]:
    """Domaines dont l'acteur est identifié, seuls au dénominateur."""
    texte = annotation.lire_texte(fichier)
    lignes = csv.DictReader(io.StringIO(texte), delimiter=annotation.separateur(fichier))
    resultat = []
    for ligne in lignes:
        if not (ligne["acteur_imite"] or "").strip() or not annotation.identifie(ligne):
            continue
        # Un même acteur peut figurer dans plusieurs registres : « GP01 + 1234 ».
        references = [r.strip() for r in (ligne["reference_acteur"] or "").split("+")]
        sites = {r: domaine_enregistrable(r) if "." in r else None for r in references}
        resultat.append(
            Annote(
                ligne["domaine"],
                dt.date.fromisoformat(ligne["date_inscription"]),
                cles(
                    re.split(r"\s+ou\s+", ligne["acteur_imite"].strip()),
                    [r for r, site in sites.items() if not site],
                    [site for site in sites.values() if site],
                ),
                ligne["indice"].strip(),
                ligne["certitude"].strip(),
            )
        )
    return resultat


@dataclass(frozen=True)
class Resultat:
    domaine: str
    indice: str
    certitude: str
    dans_liste_de_la_veille: bool
    reussites: dict[str, bool]
    acteurs_nommes: dict[str, int]


def mesurer(
    annotes: Iterable[Annote],
    entrees: Sequence[Entree],
    base: Sequence[Connu],
    outil: Sequence[AutoriseRef],
    ecarts: Sequence[int],
) -> list[Resultat]:
    resultats = []
    for a in annotes:
        par_methode = nommes(a.domaine, base, outil, ecarts)
        resultats.append(
            Resultat(
                a.domaine,
                a.indice,
                a.certitude,
                a.domaine in liste_noire(entrees, a.inscription - dt.timedelta(days=1)),
                {m: any(a.cles & acteur for acteur in n) for m, n in par_methode.items()},
                {m: len(n) for m, n in par_methode.items()},
            )
        )
    return resultats


def fausses_alertes(
    acteurs: Iterable[ActeurTire],
    base: Sequence[Connu],
    outil: Sequence[AutoriseRef],
    ecarts: Sequence[int],
) -> tuple[int, dict[str, int]]:
    """Acteurs dont un domaine officiel passe pour l'imitation d'un autre acteur.

    L'acteur testé est d'abord retiré des données de comparaison : sinon, son domaine serait
    reconnu comme officiel et aucune méthode ne pourrait se tromper. Pour la référence 3, quand un
    autre acteur porte exactement le même nom, l'alerte ne vient pas de l'écart : elle est comptée
    à part, comme homonyme.
    """
    total = 0
    alertes: Counter[str] = Counter(dict.fromkeys([OUTIL, HOMONYME, *map(reference_3, ecarts)], 0))
    for acteur in acteurs:
        if not acteur.domaines:
            continue
        total += 1
        siennes = cles([acteur.nom], [acteur.identifiant], acteur.domaines)
        autres = [c for c in base if not c.cles & siennes]
        autres_outil = [a for a in outil if not _cles_ref(a) & siennes]
        signale = {
            methode
            for domaine in acteur.domaines
            for methode, n in nommes(domaine, autres, autres_outil, (0, *ecarts)).items()
            if n
        }
        if reference_3(0) in signale:
            signale = (signale - set(map(reference_3, ecarts))) | {HOMONYME}
        alertes.update(m for m in signale if m in alertes)
    return total, dict(alertes)


def choisir_ecart(reussites: dict[int, int], alertes: dict[int, int]) -> int:
    """Meilleur rappel sous la limite de fausses alertes ; à égalité, le plus petit écart."""
    permis = [e for e in sorted(reussites) if alertes[e] <= FAUSSES_ALERTES_MAX]
    return max(permis, key=lambda e: (reussites[e], -e)) if permis else ECART_PAR_DEFAUT


def bilan(resultats: Sequence[Resultat], ecart: int | None) -> dict[str, Any]:
    """Agrégats publiables. La comparaison n'est faite que si l'écart de la référence 3 est fixé."""
    n = len(resultats)
    sortie: dict[str, Any] = {
        "domaines": n,
        "dans_la_liste_de_la_veille": sum(r.dans_liste_de_la_veille for r in resultats),
        "methodes": {},
    }
    if not n:
        return sortie
    for m in resultats[0].reussites:
        reussites = sum(r.reussites[m] for r in resultats)
        basse, haute = wilson(reussites, n)
        sortie["methodes"][m] = {
            "reussites": reussites,
            "rappel": round(reussites / n, 4),
            "intervalle": [round(basse, 4), round(haute, 4)],
            "autre_acteur_seulement": sum(
                r.acteurs_nommes[m] > 0 and not r.reussites[m] for r in resultats
            ),
            "plusieurs_acteurs": sum(r.acteurs_nommes[m] > 1 for r in resultats),
        }
    for champ in ("indice", "certitude"):
        groupes = sorted({getattr(r, champ) for r in resultats})
        sortie[f"par_{champ}"] = {
            g: {
                "domaines": sum(getattr(r, champ) == g for r in resultats),
                **{
                    m: sum(r.reussites[m] for r in resultats if getattr(r, champ) == g)
                    for m in resultats[0].reussites
                },
            }
            for g in groupes
        }
    if ecart is not None:
        references = [LISTE, LISTE_REGAFI, reference_3(ecart)]
        meilleure = max(references, key=lambda m: sortie["methodes"][m]["reussites"])
        rappel = sortie["methodes"][meilleure]["reussites"] / n
        basse = wilson(sortie["methodes"][OUTIL]["reussites"], n)[0]
        sortie["comparaison"] = {
            "meilleure_reference": meilleure,
            "outil_seul": sum(r.reussites[OUTIL] and not r.reussites[meilleure] for r in resultats),
            "reference_seule": sum(
                r.reussites[meilleure] and not r.reussites[OUTIL] for r in resultats
            ),
            "borne_basse_au_dessus_de_la_reference": basse > rappel,
            "borne_basse_au_moins_50_pour_cent": basse >= 0.5,
        }
    return sortie


def lire_deja_vus(fichier: Path) -> tuple[frozenset[str], str]:
    """Un domaine par ligne, et l'empreinte du fichier, publiée pour prouver qu'il est inchangé."""
    contenu = fichier.read_bytes()
    domaines = frozenset(
        ligne.strip().lower() for ligne in contenu.decode("utf-8").splitlines() if ligne.strip()
    )
    return domaines, hashlib.sha256(contenu).hexdigest()


def a_part(
    resultats: Sequence[Resultat], deja_vus: frozenset[str], empreinte: str, ecart: int | None
) -> dict[str, Any]:
    """Les domaines déjà vus, comptés à part : leur nombre, puis le bilan sans eux."""
    restants = [r for r in resultats if r.domaine.lower() not in deja_vus]
    return {
        "liste": len(deja_vus),
        "empreinte_sha256": empreinte,
        "annotes_et_identifies": len(resultats) - len(restants),
        "sans_eux": bilan(restants, ecart),
    }


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.usurpations")
    analyse.add_argument("--jeu", choices=sorted(annotation.JEUX), required=True)
    analyse.add_argument("--mesure-finale", action="store_true", help="requis pour le test")
    analyse.add_argument("--fichier", type=Path, required=True, help="annotation du jeu")
    analyse.add_argument("--instantane", type=Path, required=True)
    analyse.add_argument("--sgp", type=Path, required=True)
    analyse.add_argument("--psca", type=Path, required=True)
    analyse.add_argument("--regafi", type=Path, required=True)
    analyse.add_argument("--sortie", type=Path, default=Path("data") / "usurpations")
    analyse.add_argument(
        "--deja-vus", type=Path, help="domaines dont la réponse a été vue avant l'annotation"
    )
    args = analyse.parse_args(arguments)

    test = args.jeu == "test"
    if test and not args.mesure_finale:
        raise SystemExit("le jeu de test n'est mesuré qu'à la mesure finale (--mesure-finale)")
    if test and ECART_RETENU is None:
        raise SystemExit("l'écart de la référence 3 doit être figé avant la mesure finale")
    etat = annotation.etat(args.fichier, annotation.JEUX[args.jeu].objectif)
    if test and not etat.atteint:
        raise SystemExit("l'annotation du test n'est pas terminée")

    sgp, psca, regafi = (f.read_bytes() for f in (args.sgp, args.psca, args.regafi))
    listes_amf = acteurs_des_listes_amf(sgp, psca)
    acteurs = [*referentiel_versionne().acteurs, *listes_amf]
    base, outil = connus(acteurs, sgp, psca, regafi), autorises(acteurs)
    _, entrees = lire_instantane(args.instantane.read_text("utf-8"))

    ecarts = (ECART_RETENU,) if test and ECART_RETENU is not None else ECARTS
    resultats = mesurer(lire_annotes(args.fichier), entrees, base, outil, ecarts)
    resume: dict[str, Any] = {"jeu": args.jeu, "provisoire": not etat.atteint}
    ecart = ECART_RETENU
    if not test:
        tires = tirer(
            populations(referentiel_versionne().acteurs, listes_amf, regafi), "mise-au-point"
        )
        avec_domaine = [a for a in tires if a.groupe != REGAFI]
        total, alertes = fausses_alertes(avec_domaine, base, outil, ecarts)
        resume["fausses_alertes"] = {"acteurs": total, **alertes}
        if etat.atteint:
            ecart = choisir_ecart(
                {e: sum(r.reussites[reference_3(e)] for r in resultats) for e in ecarts},
                {e: alertes[reference_3(e)] for e in ecarts},
            )
    resume["ecart_de_la_reference_3"] = ecart
    resume |= bilan(resultats, ecart)
    if args.deja_vus is not None:
        resume["deja_vus"] = a_part(resultats, *lire_deja_vus(args.deja_vus), ecart)

    args.sortie.mkdir(parents=True, exist_ok=True)
    with (args.sortie / f"domaines-{args.jeu}.jsonl").open(
        "w", encoding="utf-8", newline="\n"
    ) as f:
        for r in resultats:
            f.write(json.dumps(dataclasses.asdict(r), ensure_ascii=False) + "\n")
    (args.sortie / f"bilan-{args.jeu}.json").write_text(
        json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(resume, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
