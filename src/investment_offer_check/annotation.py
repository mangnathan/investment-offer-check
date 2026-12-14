"""Tirage et suivi de l'annotation des usurpations (règles : docs/annotation-usurpations.md).

« tirer » écrit, dans un fichier local jamais publié, les domaines d'un jeu dans l'ordre fixé par
la graine, avec les colonnes à remplir. « etat » vérifie un fichier en cours d'annotation et dit
combien de domaines ont un acteur identifié. Aucune des deux n'affiche de domaine inscrit.
« chercher » retrouve la fiche d'un acteur dans les registres, par le nom que tape l'annotateur.

Le fichier du test ne se tire qu'après le gel de l'outil : le voir plus tôt pourrait influencer
la liste des domaines officiels ou les règles de ressemblance.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from investment_offer_check.collecte import domaines_exclus
from investment_offer_check.liste_amf import Entree, lire_csv
from investment_offer_check.plateformes import Genre
from investment_offer_check.recherche_registres import RechercheError, rechercher

CATEGORIE = "Usurpation"


@dataclass(frozen=True)
class Jeu:
    graine: int
    du: str
    au: str
    objectif: int


JEUX = {
    "mise_au_point": Jeu(20261203, "0000-01-01", "2025-12-31", 50),
    "test": Jeu(20261204, "2026-01-01", "2026-11-27", 50),
}

COLONNES_TIRAGE = ("rang", "domaine", "date_inscription")
COLONNES_ANNOTATION = (
    "acteur_imite",
    "reference_acteur",
    "type_acteur",
    "indice",
    "certitude",
    "secondes",
    "remarque",
)
TYPES_ACTEUR = frozenset(
    {
        "banque",
        "assureur",
        "société de gestion",
        "prestataire crypto-actifs",
        "autre acteur financier",
        "étranger hors registre français",
    }
)
INDICES = frozenset(
    {
        "marque exacte",
        "marque modifiée",
        "caractère trompeur",
        "sigle ou abréviation",
        "autre extension",
        "aucun indice dans le nom",
        "aucun acteur identifiable",
    }
)
CERTITUDES = frozenset({"certaine", "probable", "incertaine"})
AUCUN = "aucun identifiable"


class AnnotationError(ValueError):
    """Fichier d'annotation non conforme aux règles ; le message ne cite aucun domaine."""


def domaines_eligibles(entrees: Iterable[Entree], exclus: set[str]) -> dict[str, str]:
    """Domaine → date de première inscription, toutes catégories confondues.

    Un domaine est retenu s'il a au moins une inscription dans la catégorie « Usurpation »
    seule ; les inscriptions classées dans deux catégories ne comptent pas comme telles.
    """
    premiere: dict[str, str] = {}
    usurpation: set[str] = set()
    for e in entrees:
        if e.genre != Genre.DOMAINE.value:
            continue
        if e.nom not in premiere or e.date_inscription < premiere[e.nom]:
            premiere[e.nom] = e.date_inscription
        if e.categorie == CATEGORIE:
            usurpation.add(e.nom)
    return {d: premiere[d] for d in usurpation if d not in exclus}


def ordre(domaines: dict[str, str], jeu: Jeu) -> list[tuple[str, str]]:
    """Domaines du jeu (par date de première inscription), dans l'ordre fixé par la graine."""
    retenus = sorted(d for d, date in domaines.items() if jeu.du <= date <= jeu.au)
    # Tirage reproductible voulu, sans enjeu de sécurité : la graine est publique.
    melanges = random.Random(jeu.graine).sample(retenus, len(retenus))  # noqa: S311
    return [(d, domaines[d]) for d in melanges]


def ecrire_tirage(lignes: list[tuple[str, str]], sortie: Path) -> None:
    if sortie.exists():
        raise AnnotationError(f"{sortie} existe déjà : un tirage n'est jamais réécrit")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLONNES_TIRAGE + COLONNES_ANNOTATION)
        for rang, (domaine, date) in enumerate(lignes, start=1):
            w.writerow([rang, domaine, date] + [""] * len(COLONNES_ANNOTATION))
    ecrire_controle([d for d, _ in lignes], sortie)


def chemin_controle(fichier: Path) -> Path:
    return fichier.with_name(fichier.name + ".controle.json")


def _empreinte(domaines: list[str]) -> str:
    return hashlib.sha256("\n".join(domaines).encode("utf-8")).hexdigest()


def ecrire_controle(domaines: list[str], fichier: Path) -> None:
    """Nombre de lignes et empreinte de l'ordre : un tableur peut tronquer ou trier le fichier."""
    controle = {"lignes": len(domaines), "empreinte_ordre": _empreinte(domaines)}
    chemin_controle(fichier).write_text(json.dumps(controle, indent=1) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class Etat:
    annotes: int
    identifies: int
    a_part: int
    objectif: int
    disponibles: int

    @property
    def atteint(self) -> bool:
        return self.identifies >= self.objectif or self.annotes == self.disponibles


def _annotee(ligne: dict[str, str]) -> bool:
    return any((ligne.get(c) or "").strip() for c in COLONNES_ANNOTATION)


def _verifier(rang: int, ligne: dict[str, str]) -> None:
    acteur = (ligne["acteur_imite"] or "").strip()
    certitude = (ligne["certitude"] or "").strip()
    indice = (ligne["indice"] or "").strip()
    type_acteur = (ligne["type_acteur"] or "").strip()
    if not acteur:
        raise AnnotationError(f"rang {rang} : acteur_imite vide")
    if certitude not in CERTITUDES:
        raise AnnotationError(f"rang {rang} : certitude inconnue")
    if indice not in INDICES:
        raise AnnotationError(f"rang {rang} : indice inconnu")
    if acteur == AUCUN:
        if indice != "aucun acteur identifiable":
            raise AnnotationError(f"rang {rang} : « {AUCUN} » demande l'indice correspondant")
    elif type_acteur not in TYPES_ACTEUR:
        raise AnnotationError(f"rang {rang} : type_acteur inconnu")
    secondes = (ligne["secondes"] or "").strip()
    if secondes and not secondes.isdigit():
        raise AnnotationError(f"rang {rang} : secondes doit être un nombre entier")


def lire_texte(fichier: Path) -> str:
    """UTF-8, avec ou sans la marque d'en-tête qu'ajoute Excel en « CSV UTF-8 »."""
    try:
        return fichier.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AnnotationError(
            "encodage inattendu : dans Excel, enregistrer au format « CSV UTF-8 »"
        ) from None


def separateur(fichier: Path) -> str:
    """Virgule (fichier du tirage) ou point-virgule (Excel en français)."""
    en_tete = lire_texte(fichier).split("\n", 1)[0]
    return ";" if ";" in en_tete and "," not in en_tete else ","


def identifie(ligne: dict[str, str]) -> bool:
    """Acteur identifié au sens du dénominateur : nommé, avec certitude certaine ou probable."""
    return (ligne["acteur_imite"] or "").strip() != AUCUN and (
        ligne["certitude"] or ""
    ).strip() in {"certaine", "probable"}


def etat(fichier: Path, objectif: int) -> Etat:
    """Vérifie le fichier : valeurs permises et annotation dans l'ordre, sans domaine sauté."""
    lecteur = csv.DictReader(io.StringIO(lire_texte(fichier)), delimiter=separateur(fichier))
    if tuple(lecteur.fieldnames or ()) != COLONNES_TIRAGE + COLONNES_ANNOTATION:
        raise AnnotationError("colonnes inattendues")
    lignes = list(lecteur)
    controle_chemin = chemin_controle(fichier)
    if not controle_chemin.exists():
        raise AnnotationError(f"fichier de contrôle absent : {controle_chemin.name}")
    controle = json.loads(controle_chemin.read_text("utf-8"))
    if len(lignes) != controle["lignes"]:
        raise AnnotationError(
            f"{len(lignes)} lignes au lieu de {controle['lignes']} : fichier tronqué, "
            "le reprendre depuis une sauvegarde"
        )
    if _empreinte([ligne["domaine"] for ligne in lignes]) != controle["empreinte_ordre"]:
        raise AnnotationError("domaines modifiés ou dans un autre ordre que celui du tirage")
    annotes = identifies = 0
    fin_atteinte = False
    for i, ligne in enumerate(lignes, start=1):
        if int(ligne["rang"]) != i:
            raise AnnotationError(f"rang {i} : ordre du tirage modifié")
        if not _annotee(ligne):
            fin_atteinte = True
            continue
        if fin_atteinte:
            raise AnnotationError(f"rang {i} : annoté alors qu'un domaine précédent ne l'est pas")
        _verifier(i, ligne)
        annotes += 1
        identifies += int(identifie(ligne))
    return Etat(annotes, identifies, annotes - identifies, objectif, len(lignes))


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.annotation")
    commandes = analyse.add_subparsers(dest="commande", required=True)
    t = commandes.add_parser("tirer", help="écrit l'ordre d'annotation d'un jeu (fichier local)")
    t.add_argument("--jeu", choices=sorted(JEUX), required=True)
    t.add_argument("--liste", type=Path, required=True, help="fichier CSV de l'AMF")
    t.add_argument("--exclus", type=Path, required=True)
    t.add_argument("--sortie", type=Path, required=True)
    e = commandes.add_parser("etat", help="vérifie un fichier en cours d'annotation")
    e.add_argument("--jeu", choices=sorted(JEUX), required=True)
    e.add_argument("--fichier", type=Path, required=True)
    c = commandes.add_parser("chercher", help="retrouve un acteur par son nom dans les registres")
    c.add_argument("nom", nargs="+", help="nom de l'acteur, jamais un nom de domaine")
    c.add_argument("--donnees", type=Path, default=Path("data"))
    args = analyse.parse_args(arguments)
    if args.commande == "chercher":
        try:
            print(rechercher(" ".join(args.nom), args.donnees))
        except RechercheError as erreur:
            raise SystemExit(f"Recherche refusée : {erreur}") from None
        return 0
    jeu = JEUX[args.jeu]
    if args.commande == "tirer":
        entrees = lire_csv(args.liste.read_bytes()).entrees
        lignes = ordre(domaines_eligibles(entrees, domaines_exclus(args.exclus)), jeu)
        ecrire_tirage(lignes, args.sortie)
        print(f"{len(lignes)} domaines rangés pour le jeu « {args.jeu} » (graine {jeu.graine})")
        return 0
    resultat = etat(args.fichier, jeu.objectif)
    print(
        f"{resultat.annotes} annotés sur {resultat.disponibles}, {resultat.identifies} identifiés "
        f"(objectif {resultat.objectif}), {resultat.a_part} rapportés à part ; "
        + ("objectif atteint." if resultat.atteint else "continuer dans l'ordre.")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
