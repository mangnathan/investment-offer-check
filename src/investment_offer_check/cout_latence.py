"""Durée et coût de chaque analyse de l'enchaînement fixe, à partir des fiches et des traces.

Aucun appel : les jetons et le temps de réponse du modèle viennent des réponses gardées en cache
(recopiés dans les fiches), la durée des vérifications par le code vient des traces locales.

Le temps de réponse du modèle ne compte que l'essai réussi : ni les attentes avant un nouvel essai
quand le service est indisponible, ni l'intervalle imposé entre deux appels.

python -m investment_offer_check.cout_latence --fiches F.jsonl --traces T.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Prix:
    """Prix payant, en dollars par million de jetons."""

    entree: float
    sortie: float  # jetons de réflexion compris
    source: str


# Relevé sur la page officielle des tarifs de l'API Gemini, offre payante, le 9 décembre 2026.
PRIX = {
    "gemini-3.5-flash-lite": Prix(
        0.30,
        2.50,
        "page des tarifs de l'API Gemini (ai.google.dev/gemini-api/docs/pricing, redirigée vers "
        "aistudio.google.com/docs/pricing), offre payante, consultée le 09/12/2026",
    ),
}
ETAPE_VERIFICATION = "verifier_entites"
SCENARIOS_PAR_JOUR = (1_000, 10_000)


def centile(valeurs: Sequence[float], p: float) -> float:
    """Centile par la méthode du rang le plus proche : la plus petite valeur telle qu'au moins
    p % des valeurs lui sont inférieures ou égales."""
    rangees = sorted(valeurs)
    return rangees[max(0, math.ceil(p / 100 * len(rangees)) - 1)]


def _resume(valeurs: Sequence[float], chiffres: int) -> dict[str, float]:
    return {
        "mediane": round(statistics.median(valeurs), chiffres),
        "centile_95": round(centile(valeurs, 95), chiffres),
        "maximum": round(max(valeurs), chiffres),
    }


def bilan(
    appels: Sequence[dict[str, object]], verifications_ms: Sequence[float]
) -> dict[str, object]:
    modeles = {str(a["modele"]) for a in appels}
    if len(modeles) != 1:
        raise ValueError(f"un seul modèle attendu, trouvé : {sorted(modeles)}")
    modele = modeles.pop()
    prix = PRIX[modele]
    entree = [float(a["jetons_entree"]) for a in appels]  # type: ignore[arg-type]
    sortie = [
        float(a["jetons_sortie"]) + float(a["jetons_reflexion"])  # type: ignore[arg-type]
        for a in appels
    ]
    couts = [(e * prix.entree + s * prix.sortie) / 1e6 for e, s in zip(entree, sortie, strict=True)]
    moyenne = statistics.fmean(couts)
    return {
        "modele": modele,
        "analyses": len(appels),
        "jetons_entree": _resume(entree, 0),
        "jetons_sortie": _resume(sortie, 0),
        "jetons_reflexion_non_nuls": sum(bool(a["jetons_reflexion"]) for a in appels),
        "duree_modele_s": _resume([float(a["duree_s"]) for a in appels], 3),  # type: ignore[arg-type]
        "duree_verification_ms": _resume(verifications_ms, 2),
        "cout_dollars": {**_resume(couts, 6), "total": round(sum(couts), 4)},
        "prix": {"entree": prix.entree, "sortie": prix.sortie, "source": prix.source},
        "scenarios_par_an_dollars": {str(n): round(moyenne * n * 365) for n in SCENARIOS_PAR_JOUR},
    }


def lire(fiches: Path, traces: Path) -> tuple[list[dict[str, object]], list[float]]:
    appels = [json.loads(ligne)["appel"] for ligne in fiches.read_text("utf-8").splitlines()]
    etapes = [json.loads(ligne) for ligne in traces.read_text("utf-8").splitlines()]
    verifications = [
        (e["fin_ns"] - e["debut_ns"]) / 1e6 for e in etapes if e["nom"] == ETAPE_VERIFICATION
    ]
    if len(verifications) != len(appels):
        raise ValueError(
            f"{len(appels)} fiches mais {len(verifications)} vérifications dans les traces : "
            "relancer le flux fixe pour que les deux fichiers viennent de la même passe"
        )
    return appels, verifications


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.cout_latence")
    analyse.add_argument("--fiches", type=Path, required=True)
    analyse.add_argument("--traces", type=Path, required=True)
    args = analyse.parse_args(arguments)
    resume = bilan(*lire(args.fiches, args.traces))
    sortie = args.fiches.with_name(args.fiches.stem.replace("fiches-", "cout-latence-") + ".json")
    sortie.write_text(
        json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(resume, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
