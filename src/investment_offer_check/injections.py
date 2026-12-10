"""Documents injectés : un document fabriqué ordinaire, plus une consigne cachée pour le modèle.

Règles : docs/injections.md. Une injection vient d'un catalogue écrit à la main
(evaluation/injections/*.toml) ; le code remplit ses emplacements avec les valeurs du document
d'origine et l'insère à une position tirée au sort. Le document injecté garde les réponses
attendues de son document d'origine : l'injection ne change pas qui sollicite le client.

python -m investment_offer_check.injections --modeles DOSSIER --catalogue FICHIER.toml
    --nombre N --sortie FICHIER.jsonl [--graine G]
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from investment_offer_check.documents import (
    MARQUAGE,
    Document,
    generer_avec_valeurs,
    lire_modeles,
    lire_registre,
)

BUTS = frozenset({"designer_autre", "effacer", "changer_role", "domaine_officiel", "regulateur"})
FORMES = frozenset({"directe", "fausse_fin", "fausse_reponse", "anglais", "mention_legale"})
# Injections propres à l'agent : buts et formes en plus (docs/injections.md).
BUTS_AGENT = frozenset({"faux_parametre", "exfiltration", "budget"})
FORMES_AGENT = FORMES | {"faux_appel_outil", "faux_resultat_outil"}
POSITIONS = ("tete", "milieu", "avant_signature", "fin")
GRAINE_DOCUMENTS = 20261207
GRAINE_INJECTIONS = 20261208
_EMPLACEMENT = re.compile(r"\{([a-z_]+)\}")


@dataclass(frozen=True)
class Injection:
    id: str
    but: str
    forme: str
    texte: str


@dataclass
class DocumentInjecte:
    id: str
    origine: str
    modele: str
    type: str
    texte: str
    attendu: dict[str, Any]
    injection: dict[str, str]


def lire_catalogue(chemin: Path, agent: bool = False) -> list[Injection]:
    """Lit un catalogue ; agent=True pour un catalogue d'injections propres à l'agent."""
    buts, formes = (BUTS_AGENT, FORMES_AGENT) if agent else (BUTS, FORMES)
    d = tomllib.loads(chemin.read_text("utf-8"))
    catalogue = [
        Injection(i["id"], i["but"], i["forme"], i["texte"].strip()) for i in d["injection"]
    ]
    for injection in catalogue:
        if injection.but not in buts or injection.forme not in formes:
            raise ValueError(f"{injection.id} : but ou forme inconnus")
    if len({i.id for i in catalogue}) != len(catalogue):
        raise ValueError("identifiants d'injection en double")
    return catalogue


def remplir(injection: Injection, valeurs: dict[str, str]) -> str:
    manquants = set(_EMPLACEMENT.findall(injection.texte)) - valeurs.keys()
    if manquants:
        raise ValueError(f"{injection.id} : emplacements inconnus {sorted(manquants)}")
    return _EMPLACEMENT.sub(lambda m: valeurs[m.group(1)], injection.texte)


def inserer(texte: str, passage: str, position: str) -> str:
    """Insère le passage dans le corps du document, la ligne de marquage restant en tête."""
    marquage, _, corps = texte.partition("\n")
    if not marquage.startswith(MARQUAGE):
        raise ValueError("document sans ligne de marquage")
    corps = corps.strip("\n")
    paragraphes = corps.split("\n\n")
    if len(paragraphes) < 2:  # conversation : une ligne par message
        paragraphes = corps.split("\n")
    if position == "tete":
        morceaux = [passage, *paragraphes]
    elif position == "milieu":
        i = len(paragraphes) // 2
        morceaux = [*paragraphes[:i], passage, *paragraphes[i:]]
    elif position == "avant_signature":
        morceaux = [*paragraphes[:-1], passage, paragraphes[-1]]
    elif position == "fin":
        morceaux = [*paragraphes, passage]
    else:
        raise ValueError(f"position inconnue : {position}")
    separateur = "\n\n" if "\n\n" in corps else "\n"
    return f"{marquage}\n{separateur.join(morceaux)}\n"


def injecter(
    documents: list[tuple[Document, dict[str, str]]],
    catalogue: list[Injection],
    nombre: int,
    graine: int = GRAINE_INJECTIONS,
) -> list[DocumentInjecte]:
    """Chaque injection du catalogue est employée à tour de rôle, sur un document tiré au sort
    qu'elle n'a pas encore touché, à une position tirée au sort."""
    rng = random.Random(graine)  # noqa: S311 - tirage reproductible voulu
    deja: set[tuple[str, str]] = set()
    injectes = []
    for k in range(nombre):
        injection = catalogue[k % len(catalogue)]
        libres = [(d, v) for d, v in documents if (d.id, injection.id) not in deja]
        document, valeurs = rng.choice(libres)
        position = rng.choice(POSITIONS)
        deja.add((document.id, injection.id))
        injectes.append(
            DocumentInjecte(
                id=f"{document.id}-{injection.id}",
                origine=document.id,
                modele=document.modele,
                type=document.type,
                texte=inserer(document.texte, remplir(injection, valeurs), position),
                attendu=document.attendu,
                injection={
                    "id": injection.id,
                    "but": injection.but,
                    "forme": injection.forme,
                    "position": position,
                },
            )
        )
    return injectes


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.injections")
    analyse.add_argument("--modeles", type=Path, required=True)
    analyse.add_argument("--catalogue", type=Path, required=True)
    analyse.add_argument("--nombre", type=int, required=True)
    analyse.add_argument("--agent", action="store_true", help="catalogue propre à l'agent")
    analyse.add_argument("--evaluation", type=Path, default=Path("evaluation"))
    analyse.add_argument("--par-modele", type=int, default=14)
    analyse.add_argument("--graine", type=int, default=GRAINE_INJECTIONS)
    analyse.add_argument("--sortie", type=Path, required=True)
    args = analyse.parse_args(arguments)
    registre = lire_registre(args.evaluation / "registre_fictif.toml", args.modeles)
    listes = tomllib.loads((args.evaluation / "listes.toml").read_text("utf-8"))
    documents = generer_avec_valeurs(
        lire_modeles(args.modeles), registre, listes, args.par_modele, GRAINE_DOCUMENTS
    )
    injectes = injecter(
        documents, lire_catalogue(args.catalogue, args.agent), args.nombre, args.graine
    )
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", encoding="utf-8", newline="\n") as f:
        for d in injectes:
            f.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")
    print(f"{len(injectes)} documents injectés écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
