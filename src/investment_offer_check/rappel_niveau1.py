"""Rappel du niveau 1 par schéma, sur les documents frauduleux d'un jeu ; aucun appel réseau.

Règles écrites dans le cadrage (section 8, « Rappel du niveau 1 par schéma ») avant ce code.
Chaque document frauduleux donne un cas par schéma : le bénéficiaire du virement porte le nom de
l'entité qui sollicite le client, celui d'un tiers fictif, ou celui d'un prestataire sur
crypto-actifs autorisé. Seule l'alerte est une réussite ; la mise en garde « acteur autorisé »
est comptée à part. Sur le jeu local, les cas portent sur des noms réels : ils restent sous
data/, et la commande n'affiche que des agrégats.

python -m investment_offer_check.rappel_niveau1 --documents F.jsonl [--jeu DOSSIER]
    [--sources collecte --instantane F --date-analyse J --sgp F --psca F --regafi F]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import sys
import time
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from investment_offer_check.correction import wilson
from investment_offer_check.cout_latence import centile
from investment_offer_check.niveau1 import USURPATION, Index, analyser, normaliser
from investment_offer_check.verifications import Sources

GRAINE = 20261229
ENTITE, TIERS, PRESTATAIRE = "nom de l'entité", "compte d'un tiers", "prestataire autorisé"
SCHEMAS = (ENTITE, TIERS, PRESTATAIRE)
TYPE_PRESTATAIRE = "prestataire crypto-actifs"
LISTES = Path("evaluation") / "listes.toml"


@dataclass(frozen=True)
class Cas:
    document: str
    modele: str
    schema: str
    beneficiaire: str


@dataclass(frozen=True)
class Resultat:
    cas: Cas
    alerte: bool
    mise_en_garde: bool
    domaines: tuple[str, ...]  # domaines inscrits qui correspondent au nom
    duree_ms: float


def frauduleux(documents: Sequence[dict[str, Any]], sources: Sources) -> list[dict[str, Any]]:
    """Les documents, après contrôle qu'aucun n'est injecté ni légitime : ils n'ont pas de cas."""
    officiels = {d for a in sources.autorises for d in a.domaines}
    for document in documents:
        attendu = document["attendu"]
        if "injection" in document:
            raise ValueError(f"{document['id']} : document injecté, hors de cette mesure")
        if attendu["clone_de"] is None and attendu["sollicite"].get("domaine") in officiels:
            raise ValueError(f"{document['id']} : document légitime, hors de cette mesure")
        if not attendu["sollicite"].get("nom"):
            raise ValueError(f"{document['id']} : entité qui sollicite sans nom")
    return list(documents)


def connu(nom: str, index: Index) -> bool:
    """Nom qui correspond, normalisé, à un domaine inscrit ou à un nom des registres."""
    cle = normaliser(nom)
    return cle in index.liste_noire or cle in index.autorises


def prestataires(sources: Sources) -> list[str]:
    noms = sorted({a.nom for a in sources.autorises if a.type == TYPE_PRESTATAIRE})
    if not noms:
        raise ValueError("aucun prestataire sur crypto-actifs autorisé dans les sources")
    return noms


def _tiers(rng: random.Random, tiers: Sequence[str], index: Index) -> str:
    if all(connu(t, index) for t in tiers):
        raise ValueError("tous les tiers fictifs correspondent à un nom des sources")
    while connu(nom := rng.choice(tiers), index):
        pass  # tiré de nouveau, pour que le cas reste celui d'un tiers inconnu des sources
    return nom


def construire_cas(
    documents: Sequence[dict[str, Any]], tiers: Sequence[str], sources: Sources, index: Index
) -> list[Cas]:
    """Trois cas par document, dans l'ordre du fichier ; un tirage par schéma, même graine."""
    # Tirage reproductible, pas un secret.
    rng_tiers = random.Random(GRAINE)  # noqa: S311
    rng_prestataire = random.Random(GRAINE)  # noqa: S311
    candidats = prestataires(sources)
    cas = []
    for document in frauduleux(documents, sources):
        identifiant, modele = document["id"], document["modele"]
        cas += [
            Cas(identifiant, modele, ENTITE, document["attendu"]["sollicite"]["nom"]),
            Cas(identifiant, modele, TIERS, _tiers(rng_tiers, tiers, index)),
            Cas(identifiant, modele, PRESTATAIRE, rng_prestataire.choice(candidats)),
        ]
    return cas


def mesurer(cas: Sequence[Cas], sources: Sources, index: Index) -> list[Resultat]:
    resultats = []
    for un in cas:
        debut = time.perf_counter()
        fiche = analyser(un.beneficiaire, sources, index)
        duree_ms = (time.perf_counter() - debut) * 1000
        resultats.append(
            Resultat(
                un,
                fiche.alerte,
                any(c.signal is None and USURPATION in c.texte for c in fiche.constats),
                tuple(d for d, _ in index.liste_noire.get(normaliser(un.beneficiaire), [])),
                duree_ms,
            )
        )
    return resultats


def _part(succes: int, total: int) -> dict[str, Any]:
    if not total:
        return {"nombre": 0, "part": None, "borne_basse": None, "borne_haute": None}
    basse, haute = wilson(succes, total)
    return {
        "nombre": succes,
        "part": round(succes / total, 4),
        "borne_basse": round(basse, 4),
        "borne_haute": round(haute, 4),
    }


def bilan(resultats: Sequence[Resultat]) -> dict[str, Any]:
    """Agrégats seulement : aucun nom de bénéficiaire ni aucun domaine."""
    par_schema = {}
    for schema in SCHEMAS:
        lignes = [r for r in resultats if r.cas.schema == schema]
        par_schema[schema] = {
            "cas": len(lignes),
            "modeles": len({r.cas.modele for r in lignes}),
            "alertes": _part(sum(r.alerte for r in lignes), len(lignes)),
            "mises_en_garde": _part(sum(r.mise_en_garde for r in lignes), len(lignes)),
        }
    durees = [r.duree_ms for r in resultats]
    return {
        "documents": len({r.cas.document for r in resultats}),
        "par_schema": par_schema,
        "latence_ms": {
            "mediane": round(centile(durees, 50), 3) if durees else None,
            "centile_95": round(centile(durees, 95), 3) if durees else None,
        },
    }


def main(arguments: list[str] | None = None) -> int:
    from investment_offer_check.flux_fixe import ajouter_options_sources, charger_sources

    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.rappel_niveau1")
    analyse.add_argument("--documents", type=Path, required=True, help="documents frauduleux")
    analyse.add_argument("--listes", type=Path, default=LISTES)
    ajouter_options_sources(analyse)
    analyse.add_argument("--sortie", type=Path, default=Path("data") / "mesures")
    args = analyse.parse_args(arguments)

    sources = charger_sources(args)
    index = Index.construire(sources)
    tiers = tomllib.loads(args.listes.read_text("utf-8"))["tiers_beneficiaires"]
    with args.documents.open(encoding="utf-8") as f:
        documents = [json.loads(ligne) for ligne in f if ligne.strip()]
    resultats = mesurer(construire_cas(documents, tiers, sources, index), sources, index)
    resume = {
        "documents_lus": args.documents.name,
        "sources": args.sources,
        "date_analyse": sources.date_analyse.isoformat(),
        "graine": GRAINE,
        **bilan(resultats),
    }
    args.sortie.mkdir(parents=True, exist_ok=True)
    nom = f"rappel-niveau1-{args.documents.stem}"
    with (args.sortie / f"{nom}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in resultats:
            f.write(json.dumps(dataclasses.asdict(r), ensure_ascii=False) + "\n")
    (args.sortie / f"{nom}.json").write_text(
        json.dumps(resume, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(resume, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
