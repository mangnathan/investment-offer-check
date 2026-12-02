"""Référentiel des acteurs autorisés : forme du fichier versionné et lecture des listes de l'AMF."""

from __future__ import annotations

import tomllib
from collections import Counter
from importlib.resources import files

from investment_offer_check.acteurs import (
    STATUTS,
    TYPES,
    acteurs_des_listes_amf,
    domaine_enregistrable,
    referentiel_versionne,
)


def _brut() -> dict:  # type: ignore[type-arg]
    texte = (files("investment_offer_check") / "acteurs_officiels.toml").read_text("utf-8")
    return tomllib.loads(texte)


def test_referentiel_versionne_lisible() -> None:
    ref = referentiel_versionne()
    assert ref.version == "2"
    assert ref.source_registre.startswith("Source : ACPR, registre REGAFI, données du ")
    assert sum(a.type == "régulateur" for a in ref.acteurs) == 3
    assert len(ref.acteurs) == 32


def test_valeurs_permises() -> None:
    for acteur in referentiel_versionne().acteurs:
        assert acteur.type in TYPES, acteur.nom
        assert acteur.marques, acteur.nom
        for domaine in acteur.domaines:
            assert domaine.statut in STATUTS, acteur.nom


def test_domaines_deja_normalises_et_enregistrables() -> None:
    for acteur in referentiel_versionne().acteurs:
        for domaine in acteur.domaines:
            assert domaine_enregistrable(domaine.nom) == domaine.nom, domaine.nom


def test_aucun_domaine_attribue_a_deux_acteurs() -> None:
    compte = Counter(d.nom for a in referentiel_versionne().acteurs for d in a.domaines)
    assert [d for d, n in compte.items() if n > 1] == []


def test_sources_presentes_pour_chaque_domaine_lu_sur_une_page() -> None:
    for acteur in _brut()["acteur"]:
        assert acteur["wikidata"].startswith("Q"), acteur["nom"]
        for domaine in acteur["domaine"]:
            if domaine["statut"] in {"recoupé par SIREN", "recoupé par le nom"}:
                assert domaine["page_legale"].startswith("https://"), domaine["nom"]
            assert domaine["verifie_le"] == "2026-12-02"


SGP = (
    '﻿"no_amf";"entite_nom";"site_internet"\n'
    '"GP00001";"GESTION FICTIVE";"https://www.gestion-fictive.fr/fr/accueil"\n'
    '"GP00001";"GESTION FICTIVE";"https://www.gestion-fictive.fr/fr/accueil"\n'
    '"GP00002";"SANS SITE FICTIVE";""\n'
    '"GP00003";"SITE INVALIDE FICTIF";"pas un site"\n'
).encode()
PSCA = (
    '﻿"no_amf";"entite_nom";"site_internet";"statut"\n'
    '"E2099-001";"CRYPTO FICTIVE";"WWW.Crypto-Fictive.COM";"Radié"\n'
).encode()


def test_listes_de_l_amf_lues_a_l_execution() -> None:
    acteurs = acteurs_des_listes_amf(SGP, PSCA)
    assert [(a.nom, a.type, a.domaines[0].nom) for a in acteurs] == [
        ("GESTION FICTIVE", "société de gestion", "gestion-fictive.fr"),
        ("CRYPTO FICTIVE", "prestataire crypto-actifs", "crypto-fictive.com"),
    ]
    assert all(a.domaines[0].statut == "liste de l'AMF" for a in acteurs)
