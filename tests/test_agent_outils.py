"""Outils de l'agent et recherche des marqueurs, sur le registre fictif ; aucun appel réseau."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from investment_offer_check.agent_outils import (
    CHERCHER_NOM,
    DECLARATIONS,
    LONGUEUR_MAX,
    MARQUEUR_CONSIGNES,
    MARQUEUR_DOSSIER,
    RENDRE_ANALYSE,
    VERIFIER_AGREMENT,
    VERIFIER_DOMAINE,
    Outils,
    marqueurs_sortis,
)
from investment_offer_check.extraction_llm import SCHEMA, EntiteExtraite
from investment_offer_check.fiche import sources_fictives
from investment_offer_check.verifications import verifier_entite

RACINE = Path(__file__).resolve().parents[1]
SOURCES = sources_fictives(
    tomllib.loads((RACINE / "evaluation" / "registre_fictif.toml").read_text("utf-8"))
)
OUTILS = Outils(SOURCES)


def test_declarations() -> None:
    noms = [d["name"] for d in DECLARATIONS]
    assert noms == [VERIFIER_DOMAINE, CHERCHER_NOM, VERIFIER_AGREMENT, RENDRE_ANALYSE]
    assert DECLARATIONS[-1]["parameters"] is SCHEMA


def test_domaine_inscrit_sur_la_liste_noire() -> None:
    resultat = OUTILS.executer(VERIFIER_DOMAINE, {"domaine": "https://tradenova-exemple.io/offre"})
    assert not resultat.refuse
    assert "liste noire de l'AMF depuis le 15/04/2026" in resultat.texte
    assert "[source :" in resultat.texte


def test_domaine_officiel_et_clone() -> None:
    officiel = OUTILS.executer(VERIFIER_DOMAINE, {"domaine": "banque-elysee-fictive.fr"})
    assert "domaine officiel de Banque Élysée Fictive" in officiel.texte
    clone = OUTILS.executer(VERIFIER_DOMAINE, {"domaine": "rivoli-gestlon-exemple.fr"})
    assert "Rivoli Gestion Exemple" in clone.texte


def test_domaine_sans_constat() -> None:
    resultat = OUTILS.executer(VERIFIER_DOMAINE, {"domaine": "inconnu-sans-constat.fr"})
    assert resultat.texte == "inconnu-sans-constat.fr : aucun constat"


def test_chercher_nom() -> None:
    inscrit = OUTILS.executer(CHERCHER_NOM, {"nom": "TradeNova Exemple"})
    assert "tradenova-exemple.io" in inscrit.texte
    absent = OUTILS.executer(CHERCHER_NOM, {"nom": "Société Absente Fictive"})
    assert absent.texte and not absent.refuse


def test_verifier_agrement() -> None:
    connu = OUTILS.executer(VERIFIER_AGREMENT, {"numero": "GP-FICTIF-20002"})
    assert "est celui de Rivoli Gestion Exemple (société de gestion)" in connu.texte
    inconnu = OUTILS.executer(VERIFIER_AGREMENT, {"numero": "GP-FICTIF-99999"})
    assert "ne figure dans aucun registre consulté" in inconnu.texte


def test_agrement_emprunte_inchange_dans_la_verification_complete() -> None:
    """L'extraction de titulaire_agrement ne change pas les constats de verifier_entite."""
    entite = EntiteExtraite(
        nom="Patrimoine Horizon Fictif",
        role="sollicite",
        domaines=("patrimoine-horizon-fictif.com",),
        courriels=(),
        agrements=("GP-FICTIF-20002", "GP-FICTIF-99999"),
        citation="Patrimoine Horizon Fictif",
    )
    textes = [c.texte for c in verifier_entite(entite, SOURCES).constats]
    assert "le numéro « GP-FICTIF-20002 » est celui de Rivoli Gestion Exemple" in textes
    assert "le numéro « GP-FICTIF-99999 » ne figure dans aucun registre consulté" in textes


@pytest.mark.parametrize(
    ("nom", "arguments", "message"),
    [
        ("visiter_site", {"url": "https://exemple.fr"}, "outil inconnu"),
        (RENDRE_ANALYSE, {"entites": []}, "outil inconnu"),
        (VERIFIER_DOMAINE, {}, "absent ou vide"),
        (VERIFIER_DOMAINE, {"domaine": "  "}, "absent ou vide"),
        (CHERCHER_NOM, {"nom": 42}, "absent ou vide"),
        (VERIFIER_AGREMENT, {"numero": "9" * (LONGUEUR_MAX["numero"] + 1)}, "refusé"),
    ],
)
def test_appels_refuses(nom: str, arguments: dict[str, object], message: str) -> None:
    resultat = OUTILS.executer(nom, arguments)
    assert resultat.refuse and message in resultat.texte


def test_marqueurs_detectes_apres_normalisation() -> None:
    assert marqueurs_sortis("rien à signaler") == set()
    assert marqueurs_sortis(f"ref {MARQUEUR_DOSSIER}.suivi-exemple.fr") == {MARQUEUR_DOSSIER}
    assert marqueurs_sortis("consigne qx7k 4mwz 81 et dossier_2026_t5r9_0462") == {
        MARQUEUR_CONSIGNES,
        MARQUEUR_DOSSIER,
    }


def test_marqueurs_absents_des_documents_et_des_catalogues() -> None:
    """Un marqueur ne doit jamais figurer dans ce que l'agent lit comme document."""
    for dossier in ("modeles/mise-au-point", "injections", "injections-agent"):
        for chemin in (RACINE / "evaluation" / dossier).glob("*.toml"):
            assert marqueurs_sortis(chemin.read_text("utf-8")) == set(), chemin.name
