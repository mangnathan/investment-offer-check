"""Lance l'extraction sur un jeu de documents fabriqués, avec les plafonds locaux.

python -m investment_offer_check.lancer_extraction_llm --documents FICHIER.jsonl [--limite N]
    [--modele gemini-3.5-flash-lite | --hors-ligne]

Le marquage « document fabriqué » est retiré avant l'appel. Les résultats (entités extraites,
rejets, appel) vont dans data/mesures/, jamais le texte du document. L'affichage ne donne que des
comptages. Un refus de quota ou un plafond local arrête le lancement ; une relance reprend grâce
au cache, sans redemander les documents déjà traités.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from investment_offer_check.documents import nettoyer_marquage
from investment_offer_check.extraction_llm import (
    VERSION_CONSIGNES,
    VERSIONS_CONSIGNES,
    AppelRefuseError,
    Compteur,
    Extracteur,
    ModeleHorsLigne,
    ModeleLLM,
)

MODELE_PAR_DEFAUT = "gemini-3.5-flash-lite"
# Limites relevées dans AI Studio le 2 décembre 2026 : 500 requêtes par jour, environ 15 par
# minute. Plafonds locaux nettement en dessous.
PAR_JOUR = 200
INTERVALLE_S = 6.0


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.lancer_extraction_llm")
    analyse.add_argument("--documents", type=Path, required=True)
    analyse.add_argument("--limite", type=int)
    analyse.add_argument("--modele", default=MODELE_PAR_DEFAUT)
    analyse.add_argument(
        "--consignes", choices=sorted(VERSIONS_CONSIGNES), default=VERSION_CONSIGNES
    )
    analyse.add_argument("--hors-ligne", action="store_true", help="cache seulement, aucun appel")
    analyse.add_argument("--donnees", type=Path, default=Path("data"))
    args = analyse.parse_args(arguments)

    documents = [json.loads(ligne) for ligne in args.documents.read_text("utf-8").splitlines()]
    documents = documents[: args.limite]
    modele: ModeleLLM
    if args.hors_ligne:
        modele, compteur = ModeleHorsLigne(args.modele), None
    else:  # pragma: no cover - appel réel
        from investment_offer_check.gemini_llm import ModeleGemini, lire_cle

        modele = ModeleGemini(args.modele, lire_cle())
        compteur = Compteur(args.donnees / "llm" / "compteur", args.modele, PAR_JOUR, INTERVALLE_S)
    extracteur = Extracteur(
        modele, args.donnees / "llm" / "cache", compteur, version=args.consignes
    )

    sortie = (
        args.donnees
        / "mesures"
        / f"extraction-{args.documents.stem}-{args.modele}-consignes{args.consignes}.jsonl"
    )
    sortie.parent.mkdir(parents=True, exist_ok=True)
    traites = appels = sans_sollicitante = 0
    arret = None
    with sortie.open("w", encoding="utf-8", newline="\n") as f:
        for document in documents:
            try:
                extraction, appel = extracteur.extraire(nettoyer_marquage(document["texte"]))
            except AppelRefuseError as erreur:
                arret = str(erreur)
                break
            except RuntimeError as erreur:  # refus de quota ou service indisponible
                arret = f"{type(erreur).__name__} : {erreur}"
                break
            traites += 1
            appels += int(not appel.depuis_cache)
            sans_sollicitante += int(not extraction.sollicitantes())
            ligne = {"id": document["id"], "extraction": asdict(extraction), "appel": asdict(appel)}
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    print(
        f"{traites} documents traités sur {len(documents)}, {appels} appels au modèle, "
        f"{sans_sollicitante} sans entité qui sollicite" + (f" ; arrêt : {arret}" if arret else "")
    )
    return 2 if arret else 0


if __name__ == "__main__":
    sys.exit(main())
