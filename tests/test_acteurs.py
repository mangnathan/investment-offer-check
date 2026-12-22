"""Référentiel des acteurs autorisés : forme du fichier versionné et lecture des listes de l'AMF."""

from __future__ import annotations

import tomllib
from collections import Counter
from importlib.resources import files

from investment_offer_check.acteurs import (
    MARQUES_COURANTES,
    STATUTS,
    TYPES,
    acteurs_des_listes_amf,
    domaine_enregistrable,
    numero_amf,
    referentiel_versionne,
)
from investment_offer_check.sources_reelles import autorises
from investment_offer_check.verifications import aplatir, ressemblances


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


PASSEPORTS = (
    b"no_amf;entite_nom;site_internet\n"
    b"E2099-002;JETON FICTIF;jeton-fictif.fr\n"
    b"N/A - Passeport;PASSEPORT UN FICTIF;passeport-un.example\n"
    b"N/A - Passeport;PASSEPORT UN FICTIF;passeport-un.example\n"  # une ligne par activité
    b"N/A - Passeport;PASSEPORT DEUX FICTIF;passeport-deux.example\n"
)


def test_passeportes_fusionnes_par_nom_sans_numero() -> None:
    acteurs = acteurs_des_listes_amf(VIDE_SGP, PASSEPORTS)
    assert [(a.nom, a.reference) for a in acteurs] == [
        ("JETON FICTIF", "E2099-002"),
        ("PASSEPORT UN FICTIF", ""),
        ("PASSEPORT DEUX FICTIF", ""),
    ]
    assert numero_amf({"no_amf": "N/A - Passeport"}) == ""
    assert numero_amf({"no_amf": " GP01 "}) == "GP01"


def test_lecture_du_9_decembre_garde_un_seul_passeporte() -> None:
    acteurs = acteurs_des_listes_amf(VIDE_SGP, PASSEPORTS, passeports_par_nom=False)
    assert [(a.nom, a.reference) for a in acteurs] == [
        ("JETON FICTIF", "E2099-002"),
        ("PASSEPORT UN FICTIF", "N/A - Passeport"),
    ]


VIDE_SGP = b"no_amf;entite_nom;site_internet\n"


def _nommes(domaine: str, *sites: str) -> list[str]:
    """Acteurs d'une liste de l'AMF fictive auxquels un domaine ressemble."""
    lignes = "".join(f"GP{i};{site} SAS;{site}\n" for i, site in enumerate(sites))
    sgp = ("no_amf;entite_nom;site_internet\n" + lignes).encode()
    acteurs = acteurs_des_listes_amf(sgp, b"no_amf;entite_nom;site_internet\n")
    return [a.domaines[0] for a, _ in ressemblances(domaine, autorises(acteurs))]


def test_marque_des_listes_de_l_amf_cherchee_dans_le_domaine() -> None:
    sites = ("gestion-fictive.fr", "fgf.fr")
    assert _nommes("espacegestionfictive-clients.com", *sites) == ["gestion-fictive.fr"]
    assert _nommes("connexion-fgf.com", *sites) == ["fgf.fr"]  # marque courte : mot entier
    assert _nommes("connexionfgfclients.com", *sites) == []


def test_marque_courante_reconnue_seulement_si_le_nom_est_le_meme_ou_presque() -> None:
    assert _nommes("support-crypto-fictif.com", "crypto.com") == []
    assert _nommes("crypto.top", "crypto.com") == ["crypto.com"]
    assert _nommes("cripto.top", "crypto.com") == ["crypto.com"]
    assert _nommes("axe-gestion-fictive.com", "agestion.fr") == []


def test_marques_courantes_ecrites_comme_elles_sont_comparees() -> None:
    assert all(m == aplatir(m) and len(m) >= 5 for m in MARQUES_COURANTES)
