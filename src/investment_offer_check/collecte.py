"""Commandes de collecte : « quotidienne » et « rattrapage ».

Dossier de données (le dépôt privé de la collecte) :
- instantanes/AAAA-MM-JJ.json : liste de l'AMF filtrée, avec ses métadonnées et ses versions ;
- releves.jsonl : une ligne par domaine relevé (quatre champs RDAP et crt.sh). Un domaine déjà
  présent n'est jamais relevé à nouveau : ce fichier tient lieu de cache et permet la reprise ;
- bilans/AAAA-MM-JJ.json et bilans/rattrapage-AAAA-MM-JJ.json : comptages de l'exécution.

La collecte quotidienne relève les domaines inscrits à partir de DEBUT_PROSPECTIF, le lendemain
de la fermeture du test rétrospectif. Le rattrapage relève une seule fois les domaines du test
rétrospectif, moins les 20 domaines de la mesure de faisabilité, et ne calcule aucune
statistique sur eux. Son bilan ne donne que le nombre d'appels, de relevés et d'erreurs
techniques, et un seul chiffre sur les domaines eux-mêmes, pour contrôler le rattrapage : le
nombre de domaines introuvables en RDAP.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from investment_offer_check.liste_amf import (
    Entree,
    Metadonnees,
    ecart,
    empreintes,
    instantane_json,
    lire_csv,
    lire_instantane,
    lire_metadonnees,
    telecharger,
    versions,
)
from investment_offer_check.plateformes import Genre, identifier
from investment_offer_check.releves import (
    ReleveCrt,
    ReleveRdap,
    lire_amorcage,
    relever_crt,
    relever_rdap,
)
from investment_offer_check.reseau import (
    AccesRefuseError,
    Client,
    HoteRefuseError,
    PlafondAtteintError,
    RedirectionRefuseeError,
    RefusDeQuotaError,
    ReponseTropGrosseError,
    ReseauError,
)

DEBUT_PROSPECTIF = "2026-11-28"
# Empreinte publiée dans docs/exclusions-test.md le 27 novembre 2026.
EMPREINTE_EXCLUS = "a5584dc36f0062a55eefdaf34edf579adaa865f95dbbdd41a0d3402056bae80a"
PLAFONDS_QUOTIDIENS = {"datagouv": 3, "iana": 1, "rdap": 30, "crt": 30}
PAUSES = {"datagouv": 1.0, "iana": 0.0, "rdap": 2.0, "crt": 15.0}
CODE_ARRET_QUOTA = 2
FICHIER_SOURCE = "derniere-source.json"
TENTATIVES_MAX = 3
# Réponses qui renseignent sur le domaine et ne sont pas des erreurs techniques.
STATUTS_RDAP_NORMAUX = frozenset({"trouvé", "absent", "pas de serveur"})
STATUTS_CRT_NORMAUX = frozenset({"trouvé", "aucun certificat"})


def _ecrire(chemin: Path, texte: str) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8", newline="\n") as f:
        f.write(texte)


def _json(objet: Any) -> str:
    return json.dumps(objet, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def dernier_instantane(dossier: Path) -> tuple[dict[str, Any], list[Entree]] | None:
    fichiers = sorted((dossier / "instantanes").glob("*.json"))
    if not fichiers:
        return None
    return lire_instantane(fichiers[-1].read_text(encoding="utf-8"))


def derniere_source(
    dossier: Path, precedent: tuple[dict[str, Any], list[Entree]] | None
) -> Metadonnees | None:
    """Métadonnées du dernier fichier vu, même s'il n'a pas créé d'instantané."""
    chemin = dossier / FICHIER_SOURCE
    if chemin.exists():
        return Metadonnees(**json.loads(chemin.read_text("utf-8")))
    return Metadonnees(**precedent[0]["source"]) if precedent else None


def etat_releves(dossier: Path) -> dict[str, tuple[dict[str, Any], int]]:
    """Dernier relevé de chaque domaine et nombre de tentatives (une ligne par tentative)."""
    chemin = dossier / "releves.jsonl"
    etat: dict[str, tuple[dict[str, Any], int]] = {}
    if chemin.exists():
        for texte in chemin.read_text("utf-8").splitlines():
            ligne = json.loads(texte)
            precedent = etat.get(ligne["domaine"])
            etat[ligne["domaine"]] = (ligne, (precedent[1] if precedent else 0) + 1)
    return etat


def a_retenter(statut: str) -> bool:
    """Seules les erreurs techniques passagères sont retentées : délai, coupure, réponse 5xx,
    404 de crt.sh, réponse illisible (crt.sh renvoie sous charge une page HTML ou un JSON
    tronqué avec un statut 200 ; si c'est une erreur de lecture, le domaine est abandonné
    après 3 tentatives).

    Un domaine introuvable, l'absence de serveur RDAP ou de certificat sont des réponses ; une
    erreur de requête (4xx) n'est pas retentée ; un 403 arrête la source comme un refus de quota.
    Jusqu'au 20 décembre 2026, un 404 de crt.sh était noté « erreur de requête 404 » : ces
    relevés sont retentés eux aussi (RDAP note son 404 « absent », jamais sous cette forme).
    """
    return (
        statut in ("illisible", "erreur de requête 404")
        or statut.startswith("échec réseau")
        or re.fullmatch(r"échec (5\d\d|404)", statut) is not None
    )


def termines(etat: dict[str, tuple[dict[str, Any], int]]) -> set[str]:
    """Domaines à ne plus interroger : relevé sans erreur passagère, ou tentatives épuisées."""
    return {
        domaine
        for domaine, (ligne, tentatives) in etat.items()
        if tentatives >= TENTATIVES_MAX
        or not (a_retenter(ligne["rdap"]["statut"]) or a_retenter(ligne["crt"]["statut"]))
    }


def a_relever(
    entrees: Iterable[Entree], faits: set[str], du: str, au: str | None = None
) -> list[tuple[str, str]]:
    """Domaines propres aux entités, inscrits dans la période, pas encore relevés."""
    premiers: dict[str, str] = {}
    for e in entrees:
        if e.genre != Genre.DOMAINE.value or e.nom in faits or e.date_inscription < du:
            continue
        if au is not None and e.date_inscription > au:
            continue
        if e.nom not in premiers or e.date_inscription < premiers[e.nom]:
            premiers[e.nom] = e.date_inscription
    return sorted((date, domaine) for domaine, date in premiers.items())


def _sans_exception(appel: Any, *args: Any) -> Any:
    """Un échec sur un domaine est noté pour ce domaine ; seuls le plafond et le quota arrêtent."""
    try:
        return appel(*args)
    except RedirectionRefuseeError:
        return "redirection refusée"
    except HoteRefuseError:
        return "hôte refusé"
    except ReponseTropGrosseError:
        return "réponse trop grosse"
    except ReseauError as erreur:
        return f"échec réseau ({erreur})"


def relever_domaines(
    client: Client,
    dossier: Path,
    domaines: list[tuple[str, str]],
    jour: str,
    etat: dict[str, tuple[dict[str, Any], int]] | None = None,
) -> dict[str, Any]:
    """Relève chaque domaine ; lors d'une nouvelle tentative, seule la source en échec est rappelée.

    Un refus de quota ou un plafond arrête avant l'écriture de la ligne : aucune tentative
    n'est alors consommée.
    """
    etat = etat or {}
    compte: dict[str, Any] = {
        "a_relever": len(domaines),
        "releves": 0,
        "erreurs_techniques": 0,
        "erreurs_de_requete": 0,
        "rdap_absents": 0,
        "abandonnes": 0,
        "arret": None,
    }
    if not domaines:
        return compte
    try:
        serveurs = lire_amorcage(client)
        for date_inscription, domaine in domaines:
            precedent, tentatives = etat.get(domaine, (None, 0))
            if precedent and not a_retenter(precedent["rdap"]["statut"]):
                rdap = ReleveRdap(**precedent["rdap"])
            else:
                rdap = _sans_exception(relever_rdap, client, serveurs, domaine)
            if precedent and not a_retenter(precedent["crt"]["statut"]):
                crt = ReleveCrt(**precedent["crt"])
            else:
                crt = _sans_exception(relever_crt, client, domaine)
            rdap = rdap if isinstance(rdap, ReleveRdap) else ReleveRdap(rdap)
            crt = crt if isinstance(crt, ReleveCrt) else ReleveCrt(crt)
            ligne = {
                "domaine": domaine,
                "date_inscription": date_inscription,
                "date_releve": jour,
                "tentative": tentatives + 1,
                "rdap": asdict(rdap),
                "crt": asdict(crt),
            }
            chemin = dossier / "releves.jsonl"
            chemin.parent.mkdir(parents=True, exist_ok=True)
            with chemin.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(ligne, ensure_ascii=False, sort_keys=True) + "\n")
            compte["releves"] += 1
            requete = [s for s in (rdap.statut, crt.statut) if s.startswith("erreur de requête")]
            compte["erreurs_de_requete"] += len(requete)
            compte["erreurs_techniques"] += (
                int(rdap.statut not in STATUTS_RDAP_NORMAUX)
                + int(crt.statut not in STATUTS_CRT_NORMAUX)
                - len(requete)
            )
            compte["rdap_absents"] += int(rdap.statut == "absent")
            encore = a_retenter(rdap.statut) or a_retenter(crt.statut)
            compte["abandonnes"] += int(encore and tentatives + 1 >= TENTATIVES_MAX)
    except PlafondAtteintError as erreur:
        compte["arret"] = f"plafond {erreur}"
    except AccesRefuseError as erreur:
        compte["arret"] = f"accès refusé ({str(erreur).split(' :')[0]})"
    except RefusDeQuotaError as erreur:
        # Source, serveur et délai annoncé seulement : l'adresse appelée contient le domaine.
        compte["arret"] = f"refus de quota ({erreur.source or str(erreur).split(' :')[0]})"
        compte["refus"] = {"serveur": erreur.hote, "attente_annoncee": erreur.attente}
    return compte


def _arret_par_refus(compte: dict[str, Any]) -> bool:
    """Refus de quota (429) ou d'accès (403) : le workflow doit le signaler."""
    arret = compte["arret"] or ""
    return arret.startswith(("refus de quota", "accès refusé"))


def quotidienne(dossier: Path, client: Client, jour: str) -> int:
    precedent = dernier_instantane(dossier)
    meta = lire_metadonnees(client)
    meta_precedente = derniere_source(dossier, precedent)
    bilan: dict[str, Any] = {"date": jour, "fichier_inchange": meta.identiques(meta_precedente)}
    if bilan["fichier_inchange"] and precedent:
        entrees = precedent[1]
    else:
        contenu = telecharger(client)
        calcul = empreintes(contenu)
        lecture = lire_csv(contenu)
        meta_instantane = {
            "date_collecte": jour,
            "source": asdict(meta),
            "empreintes": calcul,
            "taille": len(contenu),
            "versions": versions(),
        }
        # Un fichier republié sans changement ne crée pas de nouvel instantané : seules ses
        # métadonnées sont gardées, pour reconnaître le même fichier le lendemain.
        identique = (
            precedent is not None
            and precedent[1] == lecture.entrees
            and precedent[0].get("versions") == meta_instantane["versions"]
        )
        if not identique:
            _ecrire(
                dossier / "instantanes" / f"{jour}.json", instantane_json(lecture, meta_instantane)
            )
        _ecrire(dossier / FICHIER_SOURCE, _json(asdict(meta)))
        bilan["instantane_identique"] = identique
        entrees = lecture.entrees
        nouvelles, retirees = ecart(precedent[1] if precedent else [], entrees)
        bilan |= {
            "lecture": lecture.bilan(),
            "nouvelles": len(nouvelles),
            "retirees": len(retirees),
            "ecart_somme_de_controle": meta.analysis_checksum not in (None, calcul["sha1"]),
        }
    etat = etat_releves(dossier)
    domaines = a_relever(entrees, termines(etat), DEBUT_PROSPECTIF)
    bilan["releves"] = relever_domaines(client, dossier, domaines, jour, etat)
    bilan["appels"] = dict(client.appels)
    bilan["redirections_refusees"] = dict(client.redirections_refusees)
    _ecrire(dossier / "bilans" / f"{jour}.json", _json(bilan))
    print(_json(bilan), end="")
    return CODE_ARRET_QUOTA if _arret_par_refus(bilan["releves"]) else 0


def domaines_exclus(fichier: Path) -> set[str]:
    contenu = fichier.read_bytes()
    if hashlib.sha256(contenu).hexdigest() != EMPREINTE_EXCLUS:
        raise ValueError("liste des domaines exclus différente de celle publiée le 27 novembre")
    return {identifier(ligne).nom for ligne in contenu.decode("utf-8").split()}


def _bilan_libre(dossier: Path, nom: str) -> Path:
    """Chemin de bilan qui n'écrase pas celui d'une exécution précédente du même jour."""
    chemin, rang = dossier / "bilans" / f"{nom}.json", 2
    while chemin.exists():
        chemin, rang = dossier / "bilans" / f"{nom}-{rang}.json", rang + 1
    return chemin


def rattrapage(
    dossier: Path,
    client: Client,
    liste: Path,
    exclus: Path,
    du: str,
    au: str,
    jour: str,
    limite: int | None = None,
) -> int:
    """Relevé unique ; avec limite, seulement les N premiers domaines de la période (essai)."""
    retires = domaines_exclus(exclus)
    entrees = [e for e in lire_csv(liste.read_bytes()).entrees if e.nom not in retires]
    periode = a_relever(entrees, set(), du, au)[:limite]
    etat = etat_releves(dossier)
    faits = termines(etat)
    domaines = [(date, domaine) for date, domaine in periode if domaine not in faits]
    releves = relever_domaines(client, dossier, domaines, jour, etat)
    bilan = {
        "date": jour,
        "periode": [du, au],
        "domaines_exclus": len(retires),
        "limite": limite,
        "releves": releves,
        "appels": dict(client.appels),
        "redirections_refusees": dict(client.redirections_refusees),
    }
    _ecrire(_bilan_libre(dossier, f"rattrapage-{jour}"), _json(bilan))
    print(_json(bilan), end="")
    return CODE_ARRET_QUOTA if _arret_par_refus(releves) else 0


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.collecte")
    commandes = analyse.add_subparsers(dest="commande", required=True)
    q = commandes.add_parser(
        "quotidienne", help="instantané du jour et relevé des nouveaux domaines"
    )
    q.add_argument("--donnees", type=Path, required=True)
    r = commandes.add_parser("rattrapage", help="relevé unique des domaines du test rétrospectif")
    r.add_argument("--donnees", type=Path, required=True)
    r.add_argument("--liste", type=Path, required=True, help="fichier CSV de l'AMF")
    r.add_argument("--exclus", type=Path, required=True)
    r.add_argument("--du", default="2026-01-01")
    r.add_argument("--au", default="2026-11-27")
    r.add_argument("--plafond", type=int, default=300, help="appels RDAP et crt.sh au plus")
    r.add_argument("--limite", type=int, help="essai : seulement les N premiers domaines")
    r.add_argument("--pause-rdap", type=float, default=PAUSES["rdap"], help="secondes, au moins 1")
    r.add_argument("--pause-crt", type=float, default=PAUSES["crt"], help="secondes, au moins 15")
    args = analyse.parse_args(arguments)
    jour = datetime.now(UTC).date().isoformat()
    if args.commande == "quotidienne":
        client = Client(plafonds=PLAFONDS_QUOTIDIENS, pauses=PAUSES)
        return quotidienne(args.donnees, client, jour)
    if args.pause_rdap < 1 or args.pause_crt < 15:
        analyse.error("pauses trop courtes : au moins 1 s pour RDAP et 15 s pour crt.sh")
    plafonds = {"iana": 1, "rdap": args.plafond, "crt": args.plafond}
    pauses = PAUSES | {"rdap": args.pause_rdap, "crt": args.pause_crt}
    client = Client(plafonds=plafonds, pauses=pauses)
    return rattrapage(
        args.donnees, client, args.liste, args.exclus, args.du, args.au, jour, args.limite
    )


if __name__ == "__main__":
    sys.exit(main())
