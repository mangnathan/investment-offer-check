"""Compare l'extraction par le modèle à la référence par expressions régulières.

python -m investment_offer_check.mesure_extraction --documents FICHIER.jsonl [--modele NOM]

Aucun appel au modèle : ses réponses sont lues dans le cache, et la mesure s'arrête si l'une
manque. Les deux méthodes reçoivent le même texte (marquage retiré) et le même référentiel. Les
règles de correction sont celles du cadrage (section 8, « Correction de l'extraction ») ; le
résultat est écrit dans data/mesures/, sans le texte des documents.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from investment_offer_check.correction import (
    attendus,
    domaines_du_modele,
    ensemble_correct,
    noms_du_modele,
    wilson,
)
from investment_offer_check.documents import lire_registre, nettoyer_marquage
from investment_offer_check.extraction_llm import (
    VERSION_CONSIGNES,
    VERSIONS_CONSIGNES,
    AppelRefuseError,
    Extracteur,
    ModeleHorsLigne,
)
from investment_offer_check.extraction_regex import domaine_retenu
from investment_offer_check.fiche import sources_fictives
from investment_offer_check.lancer_extraction_llm import MODELE_PAR_DEFAUT
from investment_offer_check.verifications import Sources

REGISTRE_FICTIF = Path("evaluation") / "registre_fictif.toml"


def evaluer(document: dict[str, Any], extracteur: Extracteur, sources: Sources) -> dict[str, Any]:
    texte = nettoyer_marquage(document["texte"])
    domaines, noms = attendus(document["attendu"])
    extraction, _ = extracteur.extraire(texte)
    produits_modele = domaines_du_modele(extraction)
    retenu = domaine_retenu(texte, sources)
    produits_regex = {retenu} if retenu else set()
    return {
        "id": document["id"],
        "modele_document": document.get("modele", ""),
        "attendus": sorted(domaines),
        "modele": sorted(produits_modele),
        "regex": sorted(produits_regex),
        "modele_correct": ensemble_correct(produits_modele, domaines),
        "regex_correct": ensemble_correct(produits_regex, domaines),
        "nom_correct": ensemble_correct(noms_du_modele(extraction), noms),
    }


def _taux(succes: int, total: int) -> dict[str, float | int]:
    bas, haut = wilson(succes, total)
    return {
        "succes": succes,
        "total": total,
        "taux": round(succes / total, 4) if total else 0.0,
        "borne_basse": round(bas, 4),
        "borne_haute": round(haut, 4),
    }


def resumer(lignes: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(lignes)
    modele = _taux(sum(x["modele_correct"] for x in lignes), n)
    regex = _taux(sum(x["regex_correct"] for x in lignes), n)
    par_modele: dict[str, Counter[str]] = {}
    for x in lignes:
        compte = par_modele.setdefault(x["modele_document"], Counter())
        compte["documents"] += 1
        compte["modele"] += x["modele_correct"]
        compte["regex"] += x["regex_correct"]
    return {
        "documents": n,
        "extraction_modele": modele,
        "extraction_regex": regex,
        "nom_modele": _taux(sum(x["nom_correct"] for x in lignes), n),
        "modele_seul_reussit": sum(x["modele_correct"] and not x["regex_correct"] for x in lignes),
        "regex_seule_reussit": sum(x["regex_correct"] and not x["modele_correct"] for x in lignes),
        # Lecture du cadrage : borne basse du modèle strictement supérieure au taux de la référence.
        "modele_depasse_la_reference": modele["borne_basse"] > regex["taux"],
        "par_modele_de_document": {k: dict(v) for k, v in sorted(par_modele.items())},
    }


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.mesure_extraction")
    analyse.add_argument("--documents", type=Path, required=True)
    analyse.add_argument("--modele", default=MODELE_PAR_DEFAUT)
    analyse.add_argument(
        "--consignes", choices=sorted(VERSIONS_CONSIGNES), default=VERSION_CONSIGNES
    )
    analyse.add_argument("--registre", type=Path, default=REGISTRE_FICTIF)
    analyse.add_argument(
        "--jeu",
        type=Path,
        help="dossier des modèles du jeu : son registre.toml complète le registre public",
    )
    analyse.add_argument("--donnees", type=Path, default=Path("data"))
    args = analyse.parse_args(arguments)

    sources = sources_fictives(lire_registre(args.registre, args.jeu))
    extracteur = Extracteur(
        ModeleHorsLigne(args.modele),
        args.donnees / "llm" / "cache",
        None,
        version=args.consignes,
    )
    documents = [json.loads(x) for x in args.documents.read_text("utf-8").splitlines()]
    try:
        lignes = [evaluer(d, extracteur, sources) for d in documents]
    except AppelRefuseError as erreur:
        print(f"mesure arrêtée : {erreur}")
        return 2
    resume = resumer(lignes)
    nom = f"{args.documents.stem}-{args.modele}-consignes{args.consignes}"
    sortie = args.donnees / "mesures" / f"comparaison-extraction-{nom}.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    contenu = {"resume": resume, "documents": lignes}
    sortie.write_text(json.dumps(contenu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    m, r = resume["extraction_modele"], resume["extraction_regex"]
    print(
        f"{resume['documents']} documents ; modèle {m['succes']} corrects "
        f"(borne basse {m['borne_basse']:.1%}) ; expressions régulières {r['succes']} corrects "
        f"({r['taux']:.1%}) ; modèle seul juste : {resume['modele_seul_reussit']}, "
        f"expressions régulières seules justes : {resume['regex_seule_reussit']} ; "
        "le modèle dépasse la référence : "
        + ("oui" if resume["modele_depasse_la_reference"] else "non")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
