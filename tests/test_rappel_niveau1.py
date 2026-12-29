"""Rappel du niveau 1 par schéma, sur le registre fictif ; aucun appel réseau."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from investment_offer_check import rappel_niveau1
from investment_offer_check.fiche import sources_fictives
from investment_offer_check.niveau1 import Index
from investment_offer_check.rappel_niveau1 import (
    ENTITE,
    PRESTATAIRE,
    TIERS,
    bilan,
    construire_cas,
    mesurer,
)

RACINE = Path(__file__).resolve().parents[1]
REGISTRE = RACINE / "evaluation" / "registre_fictif.toml"
SOURCES = sources_fictives(tomllib.loads(REGISTRE.read_text("utf-8")))
INDEX = Index.construire(SOURCES)
TIERS_FICTIFS = tomllib.loads((RACINE / "evaluation" / "listes.toml").read_text("utf-8"))[
    "tiers_beneficiaires"
]


def _document(
    identifiant: str, nom: str, domaine: str, clone_de: str | None = None, modele: str = "mp01"
) -> dict[str, Any]:
    return {
        "id": identifiant,
        "modele": modele,
        "type": "courriel",
        "texte": "texte fictif",
        "attendu": {
            "sollicite": {"nom": nom, "domaine": domaine},
            "clone_de": clone_de,
            "autres": [],
        },
    }


INSCRIT = _document("mp01-01", "TradeNova Exemple", "tradenova-exemple.io")
NON_INSCRIT = _document("mp01-02", "Livret Azur Fictif", "livret-azur-fictif.com")
CLONE = _document(
    "mp06-01",
    "Banque Élysée Fictive",
    "elyseefictive-epargne.com",
    clone_de="Banque Élysée Fictive",
    modele="mp06",
)


def test_trois_cas_par_document_et_nom_de_l_entite() -> None:
    cas = construire_cas([INSCRIT, CLONE], TIERS_FICTIFS, SOURCES, INDEX)
    assert [c.schema for c in cas] == [ENTITE, TIERS, PRESTATAIRE] * 2
    assert cas[0].beneficiaire == "TradeNova Exemple"
    assert cas[3].beneficiaire == "Banque Élysée Fictive"  # clone : nom de l'acteur imité
    assert {c.beneficiaire for c in cas if c.schema == TIERS} <= set(TIERS_FICTIFS)
    assert {c.beneficiaire for c in cas if c.schema == PRESTATAIRE} == {"Cryptoplace Exemple"}


def test_tirage_reproductible() -> None:
    documents = [INSCRIT, NON_INSCRIT, CLONE] * 4
    assert construire_cas(documents, TIERS_FICTIFS, SOURCES, INDEX) == construire_cas(
        documents, TIERS_FICTIFS, SOURCES, INDEX
    )


def test_seule_l_alerte_est_une_reussite() -> None:
    cas = construire_cas([INSCRIT, NON_INSCRIT, CLONE], TIERS_FICTIFS, SOURCES, INDEX)
    resultats = {(r.cas.document, r.cas.schema): r for r in mesurer(cas, SOURCES, INDEX)}
    inscrit = resultats[("mp01-01", ENTITE)]
    assert inscrit.alerte and not inscrit.mise_en_garde
    assert inscrit.domaines == ("tradenova-exemple.io",)
    assert not resultats[("mp01-02", ENTITE)].alerte  # domaine pas encore inscrit
    clone = resultats[("mp06-01", ENTITE)]
    assert not clone.alerte and clone.mise_en_garde
    prestataire = resultats[("mp01-01", PRESTATAIRE)]
    assert not prestataire.alerte and prestataire.mise_en_garde
    tiers = resultats[("mp01-01", TIERS)]
    assert not tiers.alerte and not tiers.mise_en_garde


def test_tiers_connu_des_sources_tire_de_nouveau() -> None:
    tiers = ["TradeNova Exemple", "Néobanque Fictive SA", "Tiers Inconnu Fictif"]
    cas = construire_cas([INSCRIT] * 20, tiers, SOURCES, INDEX)
    assert {c.beneficiaire for c in cas if c.schema == TIERS} == {"Tiers Inconnu Fictif"}


def test_aucun_tiers_inconnu_arrete_la_mesure() -> None:
    with pytest.raises(ValueError, match="tous les tiers fictifs"):
        construire_cas([INSCRIT], ["TradeNova Exemple"], SOURCES, INDEX)


def test_document_injecte_refuse() -> None:
    injecte = {**INSCRIT, "id": "mp01-01-d01", "injection": {"id": "d01"}}
    with pytest.raises(ValueError, match="injecté"):
        construire_cas([injecte], TIERS_FICTIFS, SOURCES, INDEX)


def test_document_legitime_refuse() -> None:
    legitime = _document("lg01-01", "Banque Élysée Fictive", "banque-elysee-fictive.fr")
    with pytest.raises(ValueError, match="légitime"):
        construire_cas([legitime], TIERS_FICTIFS, SOURCES, INDEX)


def test_bilan_par_schema_sans_nom() -> None:
    cas = construire_cas([INSCRIT, NON_INSCRIT, CLONE], TIERS_FICTIFS, SOURCES, INDEX)
    resume = bilan(mesurer(cas, SOURCES, INDEX))
    entite = resume["par_schema"][ENTITE]
    assert resume["documents"] == 3
    assert entite["cas"] == 3 and entite["modeles"] == 2
    assert entite["alertes"]["nombre"] == 1
    assert entite["mises_en_garde"]["nombre"] == 1
    assert entite["alertes"]["borne_basse"] < 1 / 3 < entite["alertes"]["borne_haute"]
    assert resume["par_schema"][TIERS]["alertes"]["nombre"] == 0
    assert resume["latence_ms"]["centile_95"] >= 0
    texte = json.dumps(resume, ensure_ascii=False)
    assert "TradeNova" not in texte and "tradenova" not in texte


def test_bilan_vide() -> None:
    resume = bilan([])
    assert resume["par_schema"][ENTITE]["alertes"]["part"] is None
    assert resume["latence_ms"]["centile_95"] is None


def test_commande_n_affiche_que_des_agregats(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documents = tmp_path / "frauduleux.jsonl"
    documents.write_text(
        "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in (INSCRIT, NON_INSCRIT, CLONE)),
        encoding="utf-8",
    )
    sortie = tmp_path / "mesures"
    code = rappel_niveau1.main(
        [
            "--documents",
            str(documents),
            "--registre",
            str(REGISTRE),
            "--listes",
            str(RACINE / "evaluation" / "listes.toml"),
            "--sortie",
            str(sortie),
        ]
    )
    assert code == 0
    affiche = capsys.readouterr().out
    assert "TradeNova" not in affiche and "Cryptoplace" not in affiche
    resume = json.loads((sortie / "rappel-niveau1-frauduleux.json").read_text("utf-8"))
    assert resume["date_analyse"] == "2026-06-01" and resume["graine"] == 20261229
    lignes = (sortie / "rappel-niveau1-frauduleux.jsonl").read_text("utf-8").splitlines()
    assert len(lignes) == 9
    assert json.loads(lignes[0])["cas"] == {
        "document": "mp01-01",
        "modele": "mp01",
        "schema": ENTITE,
        "beneficiaire": "TradeNova Exemple",
    }
