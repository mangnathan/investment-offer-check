"""Niveau 1 : recherche du nom du bénéficiaire, sur le registre fictif ; aucun appel réseau."""

from __future__ import annotations

import dataclasses
import datetime as dt
import tomllib
from pathlib import Path

import pytest

from investment_offer_check import niveau1
from investment_offer_check.acteurs import noms_des_listes_amf
from investment_offer_check.extraction_llm import EntiteExtraite, Extraction
from investment_offer_check.fiche import etablir, sources_fictives
from investment_offer_check.liste_amf import Entree, Lecture, instantane_json
from investment_offer_check.niveau1 import AUCUNE, USURPATION, Index, analyser, normaliser
from investment_offer_check.sources_reelles import charger, noms_regafi
from investment_offer_check.verifications import Signal

RACINE = Path(__file__).resolve().parents[1]
REGISTRE = RACINE / "evaluation" / "registre_fictif.toml"
SOURCES = sources_fictives(tomllib.loads(REGISTRE.read_text("utf-8")))


@pytest.mark.parametrize(
    ("nom", "attendu"),
    [
        ("TradeNova Exemple", "tradenovaexemple"),
        ("TRADENOVA-EXEMPLE SAS", "tradenovaexemple"),
        ("Tradenova Exemple S.A.S.", "tradenovaexemple"),
        ("Néobanque Fictive Ltd", "neobanquefictive"),
        ("Sasquatch Invest", "sasquatchinvest"),  # « sas » seulement comme mot séparé
        ("SA", ""),
    ],
)
def test_normaliser(nom: str, attendu: str) -> None:
    assert normaliser(nom) == attendu


def test_nom_d_un_domaine_inscrit_donne_une_alerte() -> None:
    fiche = analyser("Tradenova exemple", SOURCES)
    assert fiche.alerte
    texte = fiche.texte()
    assert "tradenova-exemple.io, inscrit sur la liste noire de l'AMF depuis le 15/04/2026" in texte
    assert "liste noire fictive du 01/06/2026" in texte


def test_nom_d_un_acteur_autorise_ni_alerte_ni_feu_vert() -> None:
    fiche = analyser("NEOBANQUE FICTIVE SA", SOURCES)
    assert not fiche.alerte
    assert len(fiche.constats) == 1
    assert fiche.constats[0].signal is None
    assert "est celui de Néobanque Fictive" in fiche.constats[0].texte
    assert USURPATION in fiche.constats[0].texte
    assert "ne veut pas dire que le bénéficiaire est fiable" in fiche.texte()


def test_aucune_correspondance() -> None:
    fiche = analyser("Vignobles Placement Fictif", SOURCES)  # domaine absent de la liste noire
    assert not fiche.alerte
    assert AUCUNE in fiche.texte()
    assert "fiable" in fiche.texte() and "niveau 2" in fiche.texte()


def test_seule_l_egalite_compte() -> None:
    assert not analyser("Tradenova Exempl", SOURCES).alerte  # ressemblance : v2


def test_nom_vide_apres_normalisation() -> None:
    fiche = analyser("S.A.", SOURCES)
    assert not fiche.alerte
    assert "aucun mot à comparer" in fiche.texte()


def test_index_construit_une_fois_par_sources() -> None:
    assert niveau1.index_de(SOURCES) is niveau1.index_de(SOURCES)
    autres = dataclasses.replace(SOURCES)
    assert niveau1.index_de(autres) is not niveau1.index_de(SOURCES)


def test_noms_des_registres_compares() -> None:
    sources = dataclasses.replace(
        SOURCES,
        noms_registres=(
            ("Courtage Fictif SARL", "registre de test"),
            ("COURTAGE FICTIF SARL", "registre de test"),
            ("Courtage-Fictif", "registre de test"),
        ),
    )
    fiche = analyser("courtage fictif", sources, Index.construire(sources))
    assert "[source : registre de test]" in fiche.texte()
    assert len(fiche.constats) == 1  # une ligne par source, chaque nom une fois
    assert "est celui de Courtage Fictif SARL, Courtage-Fictif ;" in fiche.texte()
    assert fiche.constats[0].signal is None


CSV_REGAFI = (
    "﻿id_referentiel;cib;lei;type_entite;denomination;nom_commerciaux;sigle;siren;pays;"
    "categorie;nature_autorisation\n"
    '1;[];;Personne morale;COURTAGE FICTIF;"{""Courtage Exemple"": ""2020-01-01""}";CF;;'
    "FRANCE;Agent PSP;\n"
    "2;[];;Personne physique;PRENOM NOM;;;;FRANCE;Agent PSP;\n"
    "3;[];;Libre prestation de services;BANQUE ETRANGERE FICTIVE;;;;ALLEMAGNE;x;\n"
)


def test_noms_regafi_sans_personne_physique() -> None:
    noms = noms_regafi(CSV_REGAFI.encode("utf-8"))
    assert noms == ("COURTAGE FICTIF", "Courtage Exemple", "CF", "BANQUE ETRANGERE FICTIVE")


def test_charger_avec_regafi(tmp_path: Path) -> None:
    instantane = tmp_path / "2026-12-02.json"
    entree = Entree(
        "domaine", "courtage-exemple.com", None, False, None, "site", "Usurpation", "2025-09-01"
    )
    instantane.write_text(
        instantane_json(Lecture(entrees=[entree]), {"date_collecte": "2026-12-02"}),
        encoding="utf-8",
    )
    regafi = tmp_path / "regafi-entites-2026-12-02.csv"
    regafi.write_bytes(CSV_REGAFI.encode("utf-8"))
    sources = charger(dt.date(2025, 12, 1), instantane, regafi=regafi)
    assert ("CF", "ACPR, registre REGAFI, données du 02/12/2026") in sources.noms_registres
    fiche = analyser("Courtage Exemple", sources, Index.construire(sources))
    # Le nom est à la fois un nom commercial au registre et un domaine inscrit : les deux
    # constats sont donnés, et l'inscription fait l'alerte.
    assert fiche.alerte
    assert "est celui de Courtage Exemple" in fiche.texte()


def _extraction(domaines: tuple[str, ...]) -> Extraction:
    return Extraction(
        entites=[EntiteExtraite("TradeNova Exemple", "sollicite", domaines, (), (), "c")]
    )


def test_niveau_2_entite_sans_domaine() -> None:
    fiche = etablir(_extraction(()), SOURCES)
    assert fiche.a_examiner
    assert Signal.LISTE_NOIRE in fiche.signaux


def test_niveau_2_entite_avec_domaine_sans_niveau_1() -> None:
    fiche = etablir(_extraction(("tradenova-exemple.io",)), SOURCES)
    textes = [c.texte for c in fiche.entites[0].constats]
    assert not any("le nom « TradeNova Exemple » correspond" in t for t in textes)


def test_ligne_de_commande(capsys: pytest.CaptureFixture[str]) -> None:
    code = niveau1.main(
        ["--nom", "TradeNova Exemple", "--nom", "Inconnu Fictif", "--registre", str(REGISTRE)]
    )
    sortie = capsys.readouterr().out
    assert code == 0
    assert "inscrit sur la liste noire" in sortie
    assert AUCUNE in sortie
    assert sortie.count(" ms)") == 2


def test_noms_des_listes_amf_avec_ou_sans_site() -> None:
    entete = '"no_amf";"entite_nom";"site_internet"\n'
    sgp = (
        entete + '"GP1";"GESTION AVEC SITE";"www.gestion-fictive.fr"\n'
        '"GP2";"GESTION SANS SITE";""\n"GP2";"GESTION SANS SITE";""\n'
    )
    psca = entete + '"E1";"CRYPTO FICTIVE";""\n'
    assert noms_des_listes_amf(sgp.encode(), psca.encode()) == (
        "GESTION AVEC SITE",
        "GESTION SANS SITE",
        "CRYPTO FICTIVE",
    )
