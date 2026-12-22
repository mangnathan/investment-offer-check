"""Tirage et mesure des fausses alertes, sur des acteurs fictifs ; aucun appel réseau."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from investment_offer_check import faux_positifs
from investment_offer_check.acteurs import Acteur, Domaine, acteurs_des_listes_amf
from investment_offer_check.faux_positifs import (
    AMF,
    REFERENTIEL,
    REGAFI,
    ActeurTire,
    bilan,
    mesurer,
    populations,
    tirage,
    tirer,
)
from investment_offer_check.fiche import sources_fictives

RACINE = Path(__file__).resolve().parents[1]
SOURCES = sources_fictives(
    tomllib.loads((RACINE / "evaluation" / "registre_fictif.toml").read_text("utf-8"))
)
ENTETE = "id_referentiel;type_entite;denomination;categorie\n"


def _acteur(nom: str, domaine: str, type_: str = "société de gestion", ref: str = "") -> Acteur:
    return Acteur(nom, type_, (Domaine(domaine, "test"),), (), ref)


REFERENTIEL_TEST = [
    _acteur("Banque Main", "banque-main.fr", "banque"),
    _acteur("Régulateur Fictif", "regulateur-fictif.fr", "régulateur"),
]
AMF_TEST = [_acteur(f"Gestion {i}", f"gestion-{i}.fr", ref=f"GP{i:04d}") for i in range(200)] + [
    _acteur("Banque Main Gestion", "banque-main.fr", ref="GP9999")  # domaine du référentiel
]


def _regafi(lignes: list[str]) -> bytes:
    return (ENTETE + "".join(lignes)).encode("utf-8")


REGAFI_TEST = _regafi(
    [f"{i};Personne morale;Établissement {i};Etablissement de paiement\n" for i in range(1, 250)]
    + [
        "900;Personne morale;Tabac Fictif;Agent PSP\n",
        "901;Personne morale;Change Fictif;Changeur manuel,Agent PSP\n",
        "902;Personne morale;Mixte Fictif;Etablissement de paiement,Agent PSP\n",
        "903;Personne physique;Prénom Nom;Etablissement de paiement\n",
        "904;Personne morale;GESTION 3 SAS;Entreprise d'Investissement\n",
    ]
)


def test_populations() -> None:
    groupes = populations(REFERENTIEL_TEST, AMF_TEST, REGAFI_TEST)
    assert [a.nom for a in groupes[REFERENTIEL]] == ["Banque Main"]  # sans régulateur
    assert len(groupes[AMF]) == 200  # l'acteur au domaine du référentiel est retiré
    noms = {a.nom for a in groupes[REGAFI]}
    assert "Mixte Fictif" in noms  # une autre catégorie que agent ou changeur : gardée
    assert not noms & {"Tabac Fictif", "Change Fictif", "Prénom Nom"}
    assert "GESTION 3 SAS" not in noms  # déjà compté avec son domaine officiel
    assert len(noms) == 250


def test_tirage_reproductible_et_jeux_disjoints() -> None:
    groupes = populations(REFERENTIEL_TEST, AMF_TEST, REGAFI_TEST)
    mise_au_point = tirer(groupes, "mise-au-point")
    test = tirer(groupes, "test", mise_au_point)
    assert mise_au_point == tirer(groupes, "mise-au-point")
    assert len(mise_au_point) == 1 + 21 + 50
    assert len(test) == 150 + 150
    assert not set(mise_au_point) & set(test)
    assert all(a.groupe != REFERENTIEL for a in test)


def test_tirage_independant_de_l_ordre_de_lecture() -> None:
    groupes = populations(REFERENTIEL_TEST, AMF_TEST, REGAFI_TEST)
    renverses = {g: list(reversed(a)) for g, a in groupes.items()}
    mise_au_point = tirer(groupes, "mise-au-point")
    assert tirer(groupes, "test", mise_au_point) == tirer(renverses, "test", mise_au_point)


def test_population_trop_petite() -> None:
    groupes = populations(REFERENTIEL_TEST, AMF_TEST[:100], REGAFI_TEST)
    with pytest.raises(ValueError, match="acteurs"):
        tirer(groupes, "test")


def _listes(passeportes: int) -> tuple[bytes, bytes]:
    entete = "no_amf;entite_nom;site_internet\n"
    sgp = entete + "".join(f"GP{i:04d};Gestion {i};gestion-{i}.fr\n" for i in range(200))
    psca = entete + "".join(
        f"N/A - Passeport;Passeport {i};passeport-{i}.example\n" * 2 for i in range(passeportes)
    )
    return sgp.encode(), psca.encode()


def test_tirage_garde_la_mise_au_point_et_tire_le_test_dans_les_listes_corrigees() -> None:
    sgp, psca = _listes(30)
    anciennes = populations(
        REFERENTIEL_TEST,
        acteurs_des_listes_amf(sgp, psca, passeports_par_nom=False),
        REGAFI_TEST,
    )
    mise_au_point, groupes = tirage("mise-au-point", REFERENTIEL_TEST, sgp, psca, REGAFI_TEST)
    assert mise_au_point == tirer(anciennes, "mise-au-point")
    assert len(groupes[AMF]) == 200 + 1  # un seul passeporté, comme le 9 décembre
    test, corrigees = tirage("test", REFERENTIEL_TEST, sgp, psca, REGAFI_TEST)
    assert len(corrigees[AMF]) == 200 + 30
    assert len(test) == 150 + 150
    assert not set(mise_au_point) & set(test)
    passeportes = [a for a in test if a.nom.startswith("Passeport")]
    assert passeportes and all(a.identifiant == a.nom for a in passeportes)


def test_mesure_sur_le_registre_fictif() -> None:
    acteurs = [
        ActeurTire(AMF, "1", "Néobanque Fictive", ("neobanque-fictive.com",)),
        ActeurTire(REGAFI, "2", "Rivoli Gestion Exemple", ()),
        # Nom d'un domaine inscrit : fausse alerte aux deux niveaux.
        ActeurTire(REGAFI, "3", "TradeNova Exemple", ()),
    ]
    resultats = mesurer(acteurs, SOURCES)
    assert [r.alerte_niveau1 for r in resultats] == [False, False, True]
    assert [r.alerte_niveau2 for r in resultats] == [False, False, True]
    resume = bilan(resultats)
    assert resume["niveau1"] == {
        "fausses_alertes": 1,
        "borne_haute": pytest.approx(0.7923, abs=1e-4),
    }
    assert resume["par_groupe"][REGAFI] == {"acteurs": 2, "niveau1": 1, "niveau2": 1}  # type: ignore[index]


def test_le_test_demande_la_mesure_finale(tmp_path: Path) -> None:
    fichier = tmp_path / "f"
    fichier.write_text("", encoding="utf-8")
    arguments = ["--jeu", "test", "--instantane", str(fichier), "--date-analyse", "2026-12-09"]
    arguments += ["--sgp", str(fichier), "--psca", str(fichier), "--regafi", str(fichier)]
    with pytest.raises(SystemExit, match="mesure finale"):
        faux_positifs.main(arguments)
