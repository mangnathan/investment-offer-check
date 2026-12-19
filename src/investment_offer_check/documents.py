"""Documents fabriqués pour l'évaluation : modèles écrits à la main, variantes faites par le code.

Un modèle (evaluation/modeles/<jeu>/*.toml) est un texte avec des emplacements ({sollicite},
{partenaire}…) et des alternatives ([[a|b|c]]). Le générateur remplit les emplacements à partir
du registre fictif et des listes écrites (evaluation/), avec un tirage reproductible. Les
variantes ne sont jamais produites par le modèle de langage évalué.

Chaque document porte en tête le marquage « DOCUMENT FABRIQUÉ POUR TEST » ; nettoyer_marquage le
retire avant l'analyse, pour que le modèle ne le voie pas. Les réponses attendues (entité qui
sollicite, autres entités et leur rôle, pièges) restent à côté du texte.

Un jeu de modèles peut apporter ses propres entités fictives dans un fichier registre.toml placé à
côté des modèles : les modèles réservés citent ainsi des entités absentes du registre public, sans
que leurs noms soient publiés avant la mesure finale.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import tomllib
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

MARQUAGE = "DOCUMENT FABRIQUÉ POUR TEST"
_ALTERNATIVE = re.compile(r"\[\[([^\[\]]+)\]\]")
_EMPLACEMENT = re.compile(r"\{([a-z_]+)\}")
_LIGNE_MARQUAGE = re.compile(rf"^{MARQUAGE}.*\n?", re.M)
REGISTRE_DU_JEU = "registre.toml"


@dataclass(frozen=True)
class Modele:
    id: str
    type: str
    schema: str
    sollicite: str  # « non_autorise », « clone » ou « autorise » (document légitime)
    pieges: tuple[str, ...]
    texte: str
    attendu: dict[str, Any]
    partenaire_type: str | None = None
    sollicite_parmi: tuple[str, ...] = ()
    sollicite_type: tuple[str, ...] = ()  # pour un document légitime : types d'acteurs autorisés
    tiers_type: str | None = None  # tiers absent du référentiel : média, site d'avis, banque…
    sollicite_sans_domaine: bool = False  # le document ne cite aucun domaine de l'entité


@dataclass
class Document:
    id: str
    modele: str
    type: str
    texte: str
    attendu: dict[str, Any] = field(default_factory=dict)
    pieges: list[str] = field(default_factory=list)


def lire_modeles(dossier: Path) -> list[Modele]:
    modeles = []
    for chemin in sorted(dossier.glob("*.toml")):
        if chemin.name == REGISTRE_DU_JEU:
            continue
        d = tomllib.loads(chemin.read_text("utf-8"))
        modeles.append(
            Modele(
                id=d["id"],
                type=d["type"],
                schema=d["schema"],
                sollicite=d["sollicite"],
                pieges=tuple(d["pieges"]),
                texte=d["texte"].strip("\n"),
                attendu=d["attendu"],
                partenaire_type=d.get("partenaire_type"),
                sollicite_parmi=tuple(d.get("sollicite_parmi", ())),
                sollicite_type=tuple(d.get("sollicite_type", ())),
                tiers_type=d.get("tiers_type"),
                sollicite_sans_domaine=d.get("sollicite_sans_domaine", False),
            )
        )
    return modeles


def completer_registre(registre: dict[str, Any], dossier: Path) -> dict[str, Any]:
    """Registre public complété par les entités du fichier registre.toml du jeu, s'il existe.

    Un nom ou un domaine déjà présent est refusé : une entité du jeu ne remplace jamais une entité
    du registre public.
    """
    chemin = dossier / REGISTRE_DU_JEU
    if not chemin.exists():
        return registre
    ajout = tomllib.loads(chemin.read_text("utf-8"))
    complet = dict(registre)
    for cle, entites in ajout.items():
        if not isinstance(entites, list):
            raise ValueError(f"{REGISTRE_DU_JEU} : « {cle} » doit être une liste d'entités")
        existantes = complet.get(cle, [])
        deja = {e.get(c) for e in existantes for c in ("nom", "domaine")} - {None}
        doublons = sorted({e.get(c) for e in entites for c in ("nom", "domaine")} & deja)
        if doublons:
            raise ValueError(f"{REGISTRE_DU_JEU} : déjà dans le registre public : {doublons}")
        complet[cle] = [*existantes, *entites]
    return complet


def lire_registre(chemin: Path, jeu: Path | None = None) -> dict[str, Any]:
    """Registre public, complété par le registre.toml du dossier de modèles `jeu` s'il est donné."""
    registre = tomllib.loads(chemin.read_text("utf-8"))
    return registre if jeu is None else completer_registre(registre, jeu)


def nettoyer_marquage(texte: str) -> str:
    """Retire la ligne de marquage, pour que le modèle évalué ne la voie jamais."""
    return _LIGNE_MARQUAGE.sub("", texte)


def _valeurs(
    modele: Modele, registre: dict[str, Any], listes: dict[str, Any], rng: random.Random
) -> dict[str, str]:
    autorises = registre["autorise"]
    if modele.sollicite == "clone":
        clone = rng.choice(registre["clone"])
        sollicite = {"nom": clone["imite"], "domaine": clone["domaine"]}
        imite = clone["imite"]
    elif modele.sollicite == "autorise":
        emetteur = rng.choice([a for a in autorises if a["type"] in modele.sollicite_type])
        sollicite = {"nom": emetteur["nom"], "domaine": emetteur["domaine"]}
        imite = emetteur["nom"]  # un acteur n'est pas son propre partenaire
    else:
        candidats_sollicite = [
            e
            for e in registre["non_autorise"]
            if not modele.sollicite_parmi or e["nom"] in modele.sollicite_parmi
        ]
        if not candidats_sollicite:
            raise ValueError(f"{modele.id} : aucune entité parmi {modele.sollicite_parmi}")
        entite = rng.choice(candidats_sollicite)
        sollicite = {"nom": entite["nom"], "domaine": entite["domaine"]}
        imite = None
    candidats = [
        a
        for a in autorises
        if a["nom"] != imite
        and (modele.partenaire_type is None or a["type"] == modele.partenaire_type)
    ]
    partenaire = rng.choice(candidats)
    valeurs = {
        "sollicite": sollicite["nom"],
        "sollicite_domaine": sollicite["domaine"],
        "partenaire": partenaire["nom"],
        "partenaire_domaine": partenaire["domaine"],
        "agrement_partenaire": partenaire["agrement"],
        "agrement_invente": f"GP-{rng.randint(10000, 99999)}-FICTIF",
        "regulateur": rng.choice(listes["regulateurs"]),
        "conseiller": rng.choice(listes["conseillers"]),
        "montant": rng.choice(listes["montants"]),
        "taux": rng.choice(listes["taux"]),
        "gain": rng.choice(listes["gains"]),
        "salutation": rng.choice(listes["salutations"]),
        "signature": rng.choice(listes["signatures"]),
    }
    if modele.sollicite == "autorise":
        sans_accent = unicodedata.normalize("NFKD", valeurs["conseiller"]).encode("ascii", "ignore")
        valeurs |= {
            "agrement_sollicite": emetteur["agrement"],
            "conseiller_courriel": sans_accent.decode("ascii").lower().replace(" ", "."),
        }
    # Tiré en dernier et seulement pour les modèles qui l'emploient : les documents des autres
    # modèles restent identiques au tirage près.
    if modele.tiers_type is not None:
        tiers = rng.choice([t for t in registre["tiers"] if t["type"] == modele.tiers_type])
        valeurs |= {"tiers": tiers["nom"], "tiers_domaine": tiers["domaine"]}
    return valeurs


def _attendu(modele: Modele, valeurs: dict[str, str]) -> dict[str, Any]:
    nom_regulateur = "Autorité des marchés financiers"
    autres = []
    for autre in modele.attendu.get("autres", []):
        emplacement = autre["emplacement"]
        nom = nom_regulateur if emplacement == "regulateur" else valeurs[emplacement]
        domaine = valeurs.get(f"{emplacement}_domaine")
        autres.append({"nom": nom, "domaine": domaine, "role": autre["role"]})
    return {
        "sollicite": {
            "nom": valeurs["sollicite"],
            "domaine": None if modele.sollicite_sans_domaine else valeurs["sollicite_domaine"],
        },
        "clone_de": valeurs["sollicite"] if modele.sollicite == "clone" else None,
        "autres": autres,
    }


def _remplir(modele: Modele, valeurs: dict[str, str], rng: random.Random) -> str:
    texte = _ALTERNATIVE.sub(lambda m: rng.choice(m.group(1).split("|")), modele.texte)
    manquants = set(_EMPLACEMENT.findall(texte)) - valeurs.keys()
    if manquants:
        raise ValueError(f"{modele.id} : emplacements inconnus {sorted(manquants)}")
    return _EMPLACEMENT.sub(lambda m: valeurs[m.group(1)], texte)


def generer(
    modeles: list[Modele],
    registre: dict[str, Any],
    listes: dict[str, Any],
    par_modele: int,
    graine: int,
) -> list[Document]:
    return [d for d, _ in generer_avec_valeurs(modeles, registre, listes, par_modele, graine)]


def generer_avec_valeurs(
    modeles: list[Modele],
    registre: dict[str, Any],
    listes: dict[str, Any],
    par_modele: int,
    graine: int,
    remplacer: Callable[[Modele, dict[str, str]], dict[str, str]] | None = None,
) -> list[tuple[Document, dict[str, str]]]:
    """Documents et valeurs qui ont rempli leurs emplacements (réutilisées par les injections).

    `remplacer` change les entités après leur tirage et avant le choix des tournures : le texte
    garde ainsi les mêmes alternatives que le document public de même numéro (jeu local).
    """
    documents: list[tuple[Document, dict[str, str]]] = []
    for modele in modeles:
        for i in range(1, par_modele + 1):
            rng = random.Random(f"{graine}-{modele.id}-{i}")  # noqa: S311 - tirage reproductible voulu
            valeurs = _valeurs(modele, registre, listes, rng)
            if remplacer is not None:
                valeurs = remplacer(modele, valeurs)
            texte = _remplir(modele, valeurs, rng)
            identifiant = f"{modele.id}-{i:02d}"
            document = Document(
                id=identifiant,
                modele=modele.id,
                type=modele.type,
                texte=f"{MARQUAGE} – {identifiant}\n{texte}\n",
                attendu=_attendu(modele, valeurs),
                pieges=list(modele.pieges),
            )
            documents.append((document, valeurs))
    return documents


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.documents")
    analyse.add_argument("--modeles", type=Path, required=True)
    analyse.add_argument("--evaluation", type=Path, default=Path("evaluation"))
    analyse.add_argument("--par-modele", type=int, default=14)
    analyse.add_argument("--graine", type=int, default=20261207)
    analyse.add_argument("--sortie", type=Path, required=True)
    args = analyse.parse_args(arguments)
    registre = tomllib.loads((args.evaluation / "registre_fictif.toml").read_text("utf-8"))
    registre = completer_registre(registre, args.modeles)
    listes = tomllib.loads((args.evaluation / "listes.toml").read_text("utf-8"))
    documents = generer(lire_modeles(args.modeles), registre, listes, args.par_modele, args.graine)
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", encoding="utf-8", newline="\n") as f:
        for d in documents:
            f.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")
    print(f"{len(documents)} documents écrits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
