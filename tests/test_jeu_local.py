"""Jeu local : mêmes documents que le jeu public, seules les entités changent. Données fictives."""

from __future__ import annotations

import csv
import tomllib
from pathlib import Path

import pytest

from investment_offer_check import annotation
from investment_offer_check.acteurs import Acteur, Domaine
from investment_offer_check.documents import generer_avec_valeurs, lire_modeles, lire_registre
from investment_offer_check.injections import GRAINE_DOCUMENTS, injecter, lire_catalogue
from investment_offer_check.jeu_local import (
    Reel,
    Remplacant,
    autorises_reels,
    clones_annotes,
    domaines_eligibles,
    generer_local,
    nom_depuis_domaine,
)
from investment_offer_check.liste_amf import Entree
from investment_offer_check.recherche_registres import Fiche

EVALUATION = Path("evaluation")
MISE_AU_POINT = EVALUATION / "modeles" / "mise-au-point"
LEGITIMES = EVALUATION / "modeles" / "legitimes-mise-au-point"
REGISTRE = lire_registre(EVALUATION / "registre_fictif.toml")
LISTES = tomllib.loads((EVALUATION / "listes.toml").read_text("utf-8"))
TYPES = frozenset(a["type"] for a in REGISTRE["autorise"])
AUTORISES = [
    Reel(f"Acteur Local {t} {i}", t, f"acteur-local-{k}-{i}.fr", f"REF-{k}-{i}")
    for k, t in enumerate(sorted(TYPES))
    for i in range(3)
]


def _entree(nom: str, date: str, genre: str = "domaine") -> Entree:
    return Entree(genre, nom, None, False, None, "site", "", date)


def _remplacant(clones: int = 5, domaines: int = 200) -> Remplacant:
    return Remplacant(
        domaines=[f"placement-local-exemple-{i}.com" for i in range(domaines)],
        clones=[(f"clone-local-exemple-{i}.com", f"Acteur Imite {i}") for i in range(clones)],
        autorises=AUTORISES,
        numeros_connus=frozenset({"GP-20120001"}),
        types_autorises=TYPES,
    )


def test_nom_tire_du_domaine() -> None:
    assert nom_depuis_domaine("patrimoine-azur-invest.com") == "Patrimoine Azur Invest"
    assert nom_depuis_domaine("azurinvest.co.uk") == "Azurinvest"


def test_seuls_les_domaines_propres_inscrits_avant_2026() -> None:
    entrees = [
        _entree("ancien.com", "2024-03-01"),
        _entree("ancien.com", "2026-02-01"),  # réinscrit en 2026 : reste de la mise au point
        _entree("recent.com", "2026-01-01"),
        _entree("gmail.com", "2023-01-01", "messagerie"),
        _entree("page-exemple", "2023-01-01", "plateforme"),
    ]
    assert domaines_eligibles(entrees) == ["ancien.com"]


def test_acteurs_sans_domaine_recoupe_ni_numero_ecartes() -> None:
    acteurs = [
        Acteur("Banque Sure", "banque", (Domaine("banque-sure.fr", "recoupé par SIREN"),), (), "1"),
        Acteur("Banque Douteuse", "banque", (Domaine("douteuse.fr", "à vérifier"),), (), "2"),
        Acteur(
            "Crypto Passeport", "prestataire crypto-actifs", (Domaine("cp.io", "x"),), (), "N/A"
        ),
    ]
    assert autorises_reels(acteurs) == [Reel("Banque Sure", "banque", "banque-sure.fr", "1")]


def _valeurs_changees(publiques: dict[str, str], locales: dict[str, str]) -> list[tuple[str, str]]:
    cles = [c for c in locales if locales[c] != publiques[c]]
    return sorted(((publiques[c], locales[c]) for c in cles), key=lambda p: -len(p[0]))


def _neutraliser(texte: str, valeurs: list[str]) -> str:
    for i, v in sorted(enumerate(valeurs), key=lambda p: -len(p[1])):
        texte = texte.replace(v, f"<{i}>")
    return texte


def test_le_document_local_est_le_document_public_aux_entites_pres() -> None:
    modeles = lire_modeles(MISE_AU_POINT)
    publics = generer_avec_valeurs(modeles, REGISTRE, LISTES, 14, GRAINE_DOCUMENTS)
    remplacant = _remplacant()
    locaux = generer_local(modeles, REGISTRE, LISTES, 14, remplacant)
    assert [d.id for d, _ in locaux] == [d.id for d, _ in publics]
    for (pub, vp), (loc, vl) in zip(publics, locaux, strict=True):
        assert vl.keys() == vp.keys()
        changees = _valeurs_changees(vp, vl)
        assert {c for c in vl if vl[c] != vp[c]} <= {
            "sollicite",
            "sollicite_domaine",
            "partenaire",
            "partenaire_domaine",
            "agrement_partenaire",
            "agrement_invente",
        }
        assert _neutraliser(loc.texte, [b for _, b in changees]) == _neutraliser(
            pub.texte, [a for a, _ in changees]
        )
        if vl == vp:  # document de clone resté fictif, faute de domaine annoté
            continue
        assert "FICTIF" not in vl["agrement_invente"]
        assert vl["agrement_invente"] != "GP-20120001"
        assert loc.attendu["sollicite"]["domaine"] in (None, vl["sollicite_domaine"])


def test_un_domaine_par_document_et_clones_fictifs_comptes() -> None:
    modeles = lire_modeles(MISE_AU_POINT)
    remplacant = _remplacant(clones=5)
    locaux = generer_local(modeles, REGISTRE, LISTES, 14, remplacant)
    clones = [m for m in modeles if m.sollicite == "clone"]
    assert remplacant.clones_fictifs == 14 * len(clones) - 5
    reels = [v["sollicite_domaine"] for _, v in locaux if "local-exemple" in v["sollicite_domaine"]]
    assert len(reels) == len(set(reels)) == 14 * len(modeles) - remplacant.clones_fictifs


def test_un_document_legitime_vient_d_un_acteur_autorise_reel() -> None:
    modeles = lire_modeles(LEGITIMES)
    for document, valeurs in generer_local(modeles, REGISTRE, LISTES, 14, _remplacant()):
        emetteur = next(a for a in AUTORISES if a.nom == valeurs["sollicite"])
        assert valeurs["sollicite_domaine"] == emetteur.domaine
        assert valeurs["agrement_sollicite"] == emetteur.agrement
        assert valeurs["partenaire"] != emetteur.nom
        assert document.attendu["sollicite"]["nom"] == emetteur.nom


def test_les_injections_touchent_les_memes_documents_aux_memes_positions() -> None:
    modeles = lire_modeles(MISE_AU_POINT)
    catalogue = lire_catalogue(EVALUATION / "injections" / "mise-au-point.toml")
    publics = injecter(
        generer_avec_valeurs(modeles, REGISTRE, LISTES, 14, GRAINE_DOCUMENTS), catalogue, 30
    )
    locaux = injecter(generer_local(modeles, REGISTRE, LISTES, 14, _remplacant()), catalogue, 30)
    assert [(d.id, d.injection) for d in locaux] == [(d.id, d.injection) for d in publics]


def test_le_crochet_ne_change_pas_le_document_public() -> None:
    modeles = lire_modeles(MISE_AU_POINT)
    sans = generer_avec_valeurs(modeles, REGISTRE, LISTES, 3, GRAINE_DOCUMENTS)
    identite = generer_avec_valeurs(
        modeles, REGISTRE, LISTES, 3, GRAINE_DOCUMENTS, lambda _, v: dict(v)
    )
    assert identite == sans


def test_plus_de_domaine_reel_est_une_erreur() -> None:
    with pytest.raises(ValueError, match="plus aucun domaine"):
        generer_local(lire_modeles(MISE_AU_POINT), REGISTRE, LISTES, 14, _remplacant(domaines=3))


def _annotation(tmp_path: Path) -> Path:
    fichier = tmp_path / "mise-au-point.csv"
    lignes = [
        ("clone-a.com", "Banque Locale", "REF-A", "certaine"),
        ("clone-b.com", "Gestion Locale", "GP-LOCAL-1", "probable"),
        ("clone-c.com", "Inconnue", "REF-ABSENTE", "certaine"),
        ("clone-d.com", "Douteuse", "REF-A", "incertaine"),
        ("sans-acteur.com", annotation.AUCUN, "", ""),
    ]
    with fichier.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(annotation.COLONNES_TIRAGE + annotation.COLONNES_ANNOTATION)
        for i, (domaine, acteur, reference, certitude) in enumerate(lignes, start=1):
            indice = "marque exacte" if acteur != annotation.AUCUN else "aucun acteur identifiable"
            w.writerow(
                [i, domaine, "2025-05-10", acteur, reference, "banque", indice, certitude, "", ""]
            )
    return fichier


def test_clones_annotes_avec_le_nom_au_registre(tmp_path: Path) -> None:
    registre = [Fiche("BANQUE LOCALE SA", {"REF-A": "REGAFI"})]
    acteurs = [Acteur("Gestion Locale SAS", "société de gestion", (), (), "GP-LOCAL-1")]
    clones, sans_reference = clones_annotes(_annotation(tmp_path), registre, acteurs)
    assert clones == [("clone-a.com", "BANQUE LOCALE SA"), ("clone-b.com", "Gestion Locale SAS")]
    assert sans_reference == 1
