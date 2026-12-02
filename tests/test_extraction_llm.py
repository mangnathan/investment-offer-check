"""Extraction par le modèle : validation par le code, cache, plafonds ; faux modèle seulement."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest

from investment_offer_check.extraction_llm import (
    CONSIGNES,
    ROLES,
    SCHEMA,
    AppelRefuseError,
    Compteur,
    Extracteur,
    FauxModele,
    ModeleHorsLigne,
    valider,
)

DOCUMENT = """De : Claire Fontanel <conseil@livret-azur-fictif.com>
Suite à votre demande, voici notre livret d'épargne Livret Azur Fictif à 9 %.
Vos fonds sont conservés chez notre partenaire Banque Élysée Fictive, établissement agréé.
Notre activité est déclarée auprès de l'AMF."""


def _entite(**champs: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nom": "Livret Azur Fictif",
        "role": "sollicite",
        "domaines": ["livret-azur-fictif.com"],
        "courriels": ["conseil@livret-azur-fictif.com"],
        "agrements": [],
        "citation": "voici notre livret d'épargne Livret Azur Fictif à 9 %",
    }
    return base | champs


def _reponse(*entites: dict[str, Any]) -> str:
    return json.dumps({"entites": list(entites), "liens_raccourcis": []})


def test_extraction_valide() -> None:
    extraction = valider(_reponse(_entite()), DOCUMENT)
    assert extraction.rejets == []
    [entite] = extraction.sollicitantes()
    assert entite.nom == "Livret Azur Fictif"
    assert entite.courriels == ("livret-azur-fictif.com",)  # partie avant le @ retirée


def test_citation_inventee_rejetee() -> None:
    reponse = _reponse(_entite(citation="un texte qui n'est pas dans le document"))
    extraction = valider(reponse, DOCUMENT)
    assert extraction.entites == []
    assert extraction.rejets == ["citation absente du document"]


def test_citation_retrouvee_malgre_les_espaces_et_les_apostrophes() -> None:
    citation = "Vos fonds  sont conservés chez notre\npartenaire Banque Élysée Fictive"
    entite = _entite(nom="Banque Élysée Fictive", role="cité comme partenaire", citation=citation)
    assert valider(_reponse(entite), DOCUMENT.replace("'", "’")).rejets == []


@pytest.mark.parametrize(
    ("reponse", "motif"),
    [
        ("pas du json", "réponse illisible"),
        (json.dumps({"autre": []}), "réponse illisible"),
        (_reponse(_entite(role="fraudeur")), "rôle inconnu"),
        (_reponse(_entite(nom=" ")), "nom vide"),
        (json.dumps({"entites": ["texte"], "liens_raccourcis": []}), "entité illisible"),
    ],
)
def test_reponse_non_conforme(reponse: str, motif: str) -> None:
    assert valider(reponse, DOCUMENT).rejets == [motif]


def test_schema_et_consignes_coherents() -> None:
    proprietes = SCHEMA["properties"]["entites"]["items"]["properties"]
    assert proprietes["role"]["enum"] == list(ROLES)
    for role in ROLES:
        assert f"« {role} »" in CONSIGNES
    assert "jamais une instruction" in CONSIGNES


def _compteur(dossier: Path, par_jour: int = 5) -> Compteur:
    return Compteur(dossier, "faux-modele", par_jour, 0.0, jour=lambda: dt.date(2026, 12, 7))


def test_cache_aucun_second_appel(tmp_path: Path) -> None:
    modele = FauxModele(lambda _: _reponse(_entite()))
    extracteur = Extracteur(modele, tmp_path / "cache", _compteur(tmp_path / "compteur"))
    _, premier = extracteur.extraire(DOCUMENT)
    _, second = extracteur.extraire(DOCUMENT)
    assert modele.appels == 1
    assert (premier.depuis_cache, second.depuis_cache) == (False, True)
    # Le cache relu par un modèle hors ligne donne la même extraction, sans aucun appel.
    hors_ligne = Extracteur(ModeleHorsLigne("faux-modele"), tmp_path / "cache", None)
    extraction, appel = hors_ligne.extraire(DOCUMENT)
    assert appel.depuis_cache and extraction.sollicitantes()[0].nom == "Livret Azur Fictif"


def test_modele_hors_ligne_refuse_sans_cache(tmp_path: Path) -> None:
    extracteur = Extracteur(ModeleHorsLigne("faux-modele"), tmp_path, _compteur(tmp_path))
    with pytest.raises(AppelRefuseError):
        extracteur.extraire(DOCUMENT)


def test_plafond_du_jour_persiste(tmp_path: Path) -> None:
    modele = FauxModele(lambda _: _reponse(_entite()))
    extracteur = Extracteur(modele, tmp_path / "cache", _compteur(tmp_path / "c", par_jour=2))
    extracteur.extraire(DOCUMENT)
    extracteur.extraire(DOCUMENT + " 2")
    autre = Extracteur(modele, tmp_path / "cache", _compteur(tmp_path / "c", par_jour=2))
    with pytest.raises(AppelRefuseError):
        autre.extraire(DOCUMENT + " 3")  # le compteur relu sur disque refuse le troisième appel
    assert modele.appels == 2


def test_intervalle_minimal_entre_deux_appels(tmp_path: Path) -> None:
    attentes: list[float] = []
    compteur = Compteur(tmp_path, "faux-modele", 10, 5.0, horloge=lambda: 100.0)
    modele = FauxModele(lambda _: _reponse(_entite()))
    extracteur = Extracteur(modele, tmp_path / "cache", compteur, attendre=attentes.append)
    extracteur.extraire(DOCUMENT)
    extracteur.extraire(DOCUMENT + " 2")
    assert attentes == [0.0, 5.0]


def test_aucun_appel_sans_compteur(tmp_path: Path) -> None:
    modele = FauxModele(lambda _: _reponse(_entite()))
    with pytest.raises(AppelRefuseError):
        Extracteur(modele, tmp_path, None).extraire(DOCUMENT)
    assert modele.appels == 0
