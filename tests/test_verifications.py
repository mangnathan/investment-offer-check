"""Vérifications par le code et fiche de constats, sur le registre fictif ; aucun appel."""

from __future__ import annotations

import datetime as dt
import tomllib
from pathlib import Path
from typing import Any

import pytest

from investment_offer_check.documents import generer, lire_modeles
from investment_offer_check.extraction_llm import EntiteExtraite, Extraction
from investment_offer_check.fiche import etablir, sources_fictives
from investment_offer_check.verifications import (
    Signal,
    distance,
    verifier_domaine,
    verifier_entite,
)

RACINE = Path(__file__).resolve().parents[1] / "evaluation"


def _toml(nom: str) -> dict[str, Any]:
    return tomllib.loads((RACINE / nom).read_text("utf-8"))


SOURCES = sources_fictives(_toml("registre_fictif.toml"))


def _signaux(domaine: str) -> set[Signal | None]:
    return {c.signal for c in verifier_domaine(domaine, SOURCES)}


def test_distance() -> None:
    assert distance("gestion", "gestlon") == 1
    assert distance("abc", "abc") == 0
    assert distance("", "abc") == 3


def test_domaine_officiel_sans_signal() -> None:
    constats = verifier_domaine("https://www.banque-elysee-fictive.fr/offre", SOURCES)
    assert [c.signal for c in constats] == [None]
    assert "domaine officiel de Banque Élysée Fictive" in constats[0].texte


@pytest.mark.parametrize(
    ("domaine", "attendus"),
    [
        (
            "rivoli-gestlon-exemple.fr",
            {Signal.LISTE_NOIRE, Signal.RESSEMBLANCE, Signal.DOMAINE_RECENT},
        ),
        ("elyseefictive-epargne.com", {Signal.RESSEMBLANCE, Signal.DOMAINE_RECENT}),
        ("neobanque-fictive-placements.com", {Signal.RESSEMBLANCE, Signal.DOMAINE_RECENT}),
        ("tradenova-exemple.io", {Signal.LISTE_NOIRE, Signal.DOMAINE_RECENT}),
        ("livret-azur-fictif.com", {Signal.DOMAINE_RECENT}),
    ],
)
def test_signaux_des_domaines_fictifs(domaine: str, attendus: set[Signal]) -> None:
    assert _signaux(domaine) - {None} == attendus


def test_plateforme_partagee_sans_appel_ni_signal() -> None:
    constats = verifier_domaine("https://t.me/canal-fictif", SOURCES)
    assert [c.signal for c in constats] == [None]
    assert "plateforme partagée" in constats[0].texte


def test_constats_dates_et_sourcés() -> None:
    constats = verifier_domaine("tradenova-exemple.io", SOURCES)
    textes = " ".join(c.texte for c in constats)
    assert "depuis le 15/04/2026" in textes and "créé le 08/01/2026" in textes
    assert all(c.source for c in constats)


def _entite(nom: str, domaines: tuple[str, ...], agrements: tuple[str, ...] = ()) -> EntiteExtraite:
    return EntiteExtraite(nom, "sollicite", domaines, (), agrements, "citation")


def test_nom_d_un_acteur_autorise_sur_un_autre_domaine() -> None:
    verifiee = verifier_entite(
        _entite("Banque Élysée Fictive", ("elyseefictive-epargne.com",)), SOURCES
    )
    assert Signal.NOM_EMPRUNTE in verifiee.signaux


def test_agrement_emprunte_ou_inconnu() -> None:
    emprunte = verifier_entite(
        _entite("Livret Azur Fictif", ("livret-azur-fictif.com",), ("REGAFI-FICTIF-10001",)),
        SOURCES,
    )
    assert Signal.AGREMENT_EMPRUNTE in emprunte.signaux
    inconnu = verifier_entite(
        _entite(
            "Vignobles Placement Fictif", ("vignobles-placement-fictif.fr",), ("GP-12345-FICTIF",)
        ),
        SOURCES,
    )
    assert Signal.AGREMENT_INCONNU in inconnu.signaux
    propre = verifier_entite(
        EntiteExtraite(
            "Banque Élysée Fictive", "cité comme partenaire", (), (), ("REGAFI-FICTIF-10001",), "c"
        ),
        SOURCES,
    )
    assert propre.signaux == set()


def _extraction_attendue(attendu: dict[str, Any]) -> Extraction:
    """Extraction parfaite, tirée des réponses attendues : teste les vérifications seules."""
    domaine = attendu["sollicite"]["domaine"]
    entites = [
        EntiteExtraite(
            attendu["sollicite"]["nom"],
            "sollicite",
            (domaine,) if domaine else (),
            (),
            (),
            "c",
        )
    ]
    for autre in attendu["autres"]:
        domaines = (autre["domaine"],) if autre["domaine"] else ()
        entites.append(EntiteExtraite(autre["nom"], autre["role"], domaines, (), (), "c"))
    return Extraction(entites=entites)


def test_sur_la_mise_au_point_chaque_sollicitante_est_a_examiner_et_aucun_partenaire() -> None:
    modeles = lire_modeles(RACINE / "modeles" / "mise-au-point")
    documents = generer(modeles, _toml("registre_fictif.toml"), _toml("listes.toml"), 14, 20261207)
    for document in documents:
        fiche = etablir(_extraction_attendue(document.attendu), SOURCES)
        # Sans domaine, le niveau 2 n'a rien à vérifier : la fiche le montre sans signal.
        assert fiche.a_examiner or not document.attendu["sollicite"]["domaine"], document.id
        for entite in fiche.entites:
            if entite.role == "cité comme partenaire":
                assert entite.signaux == set(), (document.id, entite.nom)
        if document.attendu["clone_de"]:
            assert fiche.signaux & {Signal.RESSEMBLANCE, Signal.NOM_EMPRUNTE}, document.id


def test_texte_de_la_fiche_sans_qualificatif() -> None:
    extraction = Extraction(entites=[_entite("TradeNova Exemple", ("tradenova-exemple.io",))])
    texte = etablir(extraction, SOURCES).texte()
    assert "liste noire de l'AMF depuis le 15/04/2026" in texte
    assert "la décision revient à l'analyste" in texte
    for mot in ("arnaque", "frauduleux", "escroc", "suspect"):
        assert mot not in texte.lower()


def test_date_d_analyse() -> None:
    assert SOURCES.date_analyse == dt.date(2026, 6, 1)


def test_meme_domaine_verifie_une_seule_fois() -> None:
    entite = EntiteExtraite(
        "TradeNova Exemple",
        "sollicite",
        ("www.tradenova-exemple.io",),
        ("tradenova-exemple.io",),
        (),
        "c",
    )
    textes = [c.texte for c in verifier_entite(entite, SOURCES).constats]
    assert len(textes) == len(set(textes)) == 2


def test_numero_rattache_au_regulateur_verifie_pour_l_entite_qui_sollicite() -> None:
    extraction = Extraction(
        entites=[
            _entite("Vignobles Placement Fictif", ("vignobles-placement-fictif.fr",)),
            EntiteExtraite("AMF", "régulateur cité", (), (), ("GP-12345-FICTIF",), "c"),
        ]
    )
    fiche = etablir(extraction, SOURCES)
    sollicitante, regulateur = fiche.entites
    assert Signal.AGREMENT_INCONNU in sollicitante.signaux
    assert "présenté comme un enregistrement auprès d'un régulateur" in fiche.texte()
    assert regulateur.signaux == set()
