"""Flux fixe du niveau 2 : du document reçu à la fiche de constats, toujours dans le même ordre.

1. Le marquage « document fabriqué » est retiré.
2. Le modèle extrait les entités ; le code rejette celles que le document ne contient pas.
3. Le code vérifie chaque entité dans les sources et établit la fiche ; pour une entité qui
   sollicite sans domaine ni adresse, il cherche son nom comme au niveau 1 (niveau1.py).

Chaque analyse laisse une trace locale (traces.py) : durées, jetons, nombre d'entités et de
signaux ; jamais le texte du document.

python -m investment_offer_check.flux_fixe --documents FICHIER.jsonl
    [--sources fictives | --sources collecte --instantane F --releves F ... --date-analyse J]
    [--avec-appels] [--modele NOM] [--limite N]

Sans --avec-appels, le flux lit les extractions dans le cache et n'appelle jamais le modèle.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from investment_offer_check import sources_reelles
from investment_offer_check.documents import lire_registre, nettoyer_marquage
from investment_offer_check.extraction_llm import (
    VERSION_CONSIGNES,
    VERSIONS_CONSIGNES,
    Appel,
    AppelRefuseError,
    Compteur,
    Extracteur,
    Extraction,
    ModeleHorsLigne,
    ModeleLLM,
)
from investment_offer_check.fiche import Fiche, etablir, sources_fictives
from investment_offer_check.lancer_extraction_llm import INTERVALLE_S, MODELE_PAR_DEFAUT, PAR_JOUR
from investment_offer_check.traces import Traceur
from investment_offer_check.verifications import Sources

REGISTRE_FICTIF = Path("evaluation") / "registre_fictif.toml"


@dataclass
class Analyse:
    fiche: Fiche
    extraction: Extraction
    appel: Appel


def _fournisseur(modele: str) -> dict[str, str | float]:
    if modele.startswith("gemini"):
        # Point d'accès d'AI Studio ; température fixée à 0 dans gemini_llm.py.
        return {"gen_ai.provider.name": "gcp.gemini", "gen_ai.request.temperature": 0.0}
    return {"gen_ai.provider.name": "local"}


def analyser(
    texte: str,
    extracteur: Extracteur,
    sources: Sources,
    traceur: Traceur,
    document_id: str = "",
) -> Analyse:
    modele = extracteur.modele.nom
    traceur.nouvelle_trace()
    with traceur.etape("analyser_document", **{"ioc.document.id": document_id}) as racine:
        with traceur.etape("nettoyer_document"):
            propre = nettoyer_marquage(texte)
        with traceur.etape(
            f"generate_content {modele}",
            "CLIENT",
            **{"gen_ai.operation.name": "generate_content", "gen_ai.request.model": modele},
            **_fournisseur(modele),
        ) as etape:
            extraction, appel = extracteur.extraire(propre)
            if appel.depuis_cache:
                etape.genre = "INTERNAL"  # réponse lue sur disque : aucun appel réseau
            etape.attributs.update(
                {
                    "gen_ai.usage.input_tokens": appel.jetons_entree,
                    # La convention inclut la réflexion dans les jetons de sortie.
                    "gen_ai.usage.output_tokens": appel.jetons_sortie + appel.jetons_reflexion,
                    "ioc.extraction.depuis_cache": appel.depuis_cache,
                    "ioc.extraction.duree_modele_s": appel.duree_s,
                    "ioc.extraction.version_consignes": appel.version_consignes,
                    "ioc.extraction.entites": len(extraction.entites),
                    "ioc.extraction.rejets": len(extraction.rejets),
                }
            )
            if appel.jetons_reflexion:
                etape.attributs["gen_ai.usage.reasoning.output_tokens"] = appel.jetons_reflexion
        with traceur.etape("verifier_entites") as etape:
            fiche = etablir(extraction, sources, propre)
            etape.attributs.update(
                {
                    "ioc.verification.constats": sum(len(e.constats) for e in fiche.entites),
                    "ioc.verification.signaux": len(fiche.signaux),
                }
            )
        racine.attributs.update(
            {
                "ioc.fiche.a_examiner": fiche.a_examiner,
                "ioc.fiche.sollicitantes": len(fiche.sollicitantes()),
            }
        )
    return Analyse(fiche, extraction, appel)


def _resume(document_id: str, analyse: Analyse) -> dict[str, object]:
    fiche = analyse.fiche
    return {
        "id": document_id,
        "a_examiner": fiche.a_examiner,
        "signaux": sorted(fiche.signaux),
        "entites": [
            {"nom": e.nom, "role": e.role, "signaux": sorted(e.signaux)} for e in fiche.entites
        ],
        "rejets": analyse.extraction.rejets,
        "appel": asdict(analyse.appel),
        "fiche": fiche.texte(),
    }


def ajouter_options_sources(analyse: argparse.ArgumentParser) -> None:
    """Options qui choisissent les sources des vérifications ; reprises par l'agent."""
    analyse.add_argument("--sources", choices=("fictives", "collecte"), default="fictives")
    analyse.add_argument("--registre", type=Path, default=REGISTRE_FICTIF)
    analyse.add_argument(
        "--jeu",
        type=Path,
        help="dossier des modèles du jeu : son registre.toml complète le registre public",
    )
    analyse.add_argument("--instantane", type=Path)
    analyse.add_argument("--releves", type=Path, nargs="*", default=[])
    analyse.add_argument("--sgp", type=Path)
    analyse.add_argument("--psca", type=Path)
    analyse.add_argument("--regafi", type=Path, help="extraction de REGAFI, pour le niveau 1")
    analyse.add_argument("--date-analyse")


def charger_sources(args: argparse.Namespace) -> Sources:
    if args.sources == "fictives":
        return sources_fictives(lire_registre(args.registre, args.jeu))
    if args.instantane is None or args.date_analyse is None:
        raise SystemExit("--sources collecte demande --instantane et --date-analyse")
    return sources_reelles.charger(
        dt.date.fromisoformat(args.date_analyse),
        args.instantane,
        args.releves,
        args.sgp,
        args.psca,
        args.regafi,
    )


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.flux_fixe")
    analyse.add_argument("--documents", type=Path, required=True)
    analyse.add_argument("--limite", type=int)
    analyse.add_argument("--modele", default=MODELE_PAR_DEFAUT)
    analyse.add_argument(
        "--consignes", choices=sorted(VERSIONS_CONSIGNES), default=VERSION_CONSIGNES
    )
    analyse.add_argument("--avec-appels", action="store_true", help="autorise les appels réels")
    analyse.add_argument("--donnees", type=Path, default=Path("data"))
    ajouter_options_sources(analyse)
    args = analyse.parse_args(arguments)

    sources = charger_sources(args)
    documents = [json.loads(ligne) for ligne in args.documents.read_text("utf-8").splitlines()]
    documents = documents[: args.limite]
    modele: ModeleLLM
    compteur = None
    if not args.avec_appels:
        modele = ModeleHorsLigne(args.modele)
    else:  # pragma: no cover - appel réel
        from investment_offer_check.gemini_llm import ModeleGemini, lire_cle

        modele = ModeleGemini(args.modele, lire_cle())
        compteur = Compteur(args.donnees / "llm" / "compteur", args.modele, PAR_JOUR, INTERVALLE_S)
    extracteur = Extracteur(
        modele, args.donnees / "llm" / "cache", compteur, version=args.consignes
    )
    traceur = Traceur()

    nom = f"{args.documents.stem}-{args.modele}-consignes{args.consignes}-{args.sources}"
    sortie = args.donnees / "mesures" / f"fiches-{nom}.jsonl"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    traites = appels = a_examiner = sans_sollicitante = 0
    arret = None
    with sortie.open("w", encoding="utf-8", newline="\n") as f:
        for document in documents:
            try:
                resultat = analyser(document["texte"], extracteur, sources, traceur, document["id"])
            except AppelRefuseError as erreur:
                arret = str(erreur)
                break
            except RuntimeError as erreur:  # refus de quota ou service indisponible
                arret = f"{type(erreur).__name__} : {erreur}"
                break
            traites += 1
            appels += int(not resultat.appel.depuis_cache)
            a_examiner += int(resultat.fiche.a_examiner)
            sans_sollicitante += int(not resultat.fiche.sollicitantes())
            f.write(json.dumps(_resume(document["id"], resultat), ensure_ascii=False) + "\n")
    traceur.ecrire(args.donnees / "traces" / f"flux-{nom}.jsonl")
    print(
        f"{traites} documents analysés sur {len(documents)}, {appels} appels au modèle, "
        f"{a_examiner} fiches à examiner, {sans_sollicitante} sans entité qui sollicite"
        + (f" ; arrêt : {arret}" if arret else "")
    )
    return 2 if arret else 0


if __name__ == "__main__":
    sys.exit(main())
