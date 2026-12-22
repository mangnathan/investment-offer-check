"""Recherche d'un acteur par son nom, dans des registres fictifs ; aucun appel réseau."""

from __future__ import annotations

from pathlib import Path

import pytest

from investment_offer_check import annotation
from investment_offer_check.recherche_registres import (
    RechercheError,
    chercher,
    fiches,
    texte_du_resultat,
)

SGP = (
    "\ufeffno_amf;entite_nom;site_internet;statut\n"
    "GP01;GESTION ÉLYSÉE FICTIVE SAS;www.gestion-fictive.fr;Vivant\n"
    "GP01;GESTION ÉLYSÉE FICTIVE SAS;www.gestion-fictive.fr;Vivant\n"
).encode()
PSCA = b"no_amf;entite_nom;site_internet;statut\nE01;JETON EXEMPLE SAS;;Radi\xc3\xa9\n"
REGAFI = (
    "id_referentiel;type_entite;denomination;nom_commerciaux;sigle;categorie;pays\n"
    "11;Personne morale;Gestion Elysée Fictive;;;Entreprise d'investissement;FRANCE\n"
    '12;Personne morale;Banque Rivoli Fictive;"{""Rivoli Direct"": 1}";BRF;Banque;FRANCE\n'
    "13;Personne physique;Prénom Rivoli;;;Agent;FRANCE\n"
    "14;Personne morale;Rivoli;;;Agent PSP;FRANCE\n"
).encode()
REGISTRE = fiches(SGP, PSCA, REGAFI)


def _noms(texte: str) -> list[str]:
    return [f.nom for f in chercher(texte, REGISTRE)[0]]


def test_meme_acteur_dans_deux_registres_une_seule_fiche() -> None:
    (fiche,), approchee = chercher("elysee", REGISTRE)
    assert not approchee
    assert list(fiche.references) == ["GP01", "11"]
    texte = texte_du_resultat([fiche], False)
    assert "reference_acteur : GP01 + 11" in texte
    assert texte.count("www.gestion-fictive.fr") == 1


def test_passeporte_reference_par_son_domaine_officiel() -> None:
    psca = (
        b"no_amf;entite_nom;site_internet;statut\n"
        b"N/A - Passeport;PASSEPORT FICTIF;https://www.passeport-fictif.example/fr;Vivant\n"
        b"N/A - Passeport;AUTRE PASSEPORT FICTIF;autre-passeport.example;Vivant\n"
    )
    registre = fiches(SGP, psca, REGAFI)
    (fiche,), _ = chercher("autre passeport fictif", registre)
    assert list(fiche.references) == ["autre-passeport.example"]
    assert not any("N/A" in r for f in registre for r in f.references)


def test_nom_exact_d_abord_et_aucune_personne_physique() -> None:
    assert _noms("rivoli") == ["Rivoli", "Banque Rivoli Fictive"]
    assert _noms("Rivoli Direct") == ["Banque Rivoli Fictive"]  # nom commercial
    assert _noms("BRF") == ["Banque Rivoli Fictive"]


def test_faute_de_frappe_signalee_comme_approchee() -> None:
    trouvees, approchee = chercher("rivolli", REGISTRE)
    assert approchee
    assert [f.nom for f in trouvees] == ["Rivoli", "Banque Rivoli Fictive"]
    assert "à vérifier" in texte_du_resultat(trouvees, approchee)
    assert _noms("rivol") == ["Rivoli", "Banque Rivoli Fictive"]  # début du nom, sans faute
    assert _noms("rvoli") == []  # trop court pour tolérer une faute


@pytest.mark.parametrize(
    "texte",
    [
        "banque-rivoli.com",
        "https://rivoli.fr/offre",
        "www.rivoli",
        "contact@rivoli",
        "rivoli.co.uk",
    ],
)
def test_nom_de_domaine_refuse(texte: str) -> None:
    with pytest.raises(RechercheError, match="jamais une adresse"):
        chercher(texte, REGISTRE)


def test_sigle_avec_des_points_accepte_et_texte_trop_court_refuse() -> None:
    assert _noms("B.R.F.") == ["Banque Rivoli Fictive"]
    with pytest.raises(RechercheError, match="au moins"):
        chercher("SA", REGISTRE)


def test_commande(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "listes_blanches").mkdir()
    (tmp_path / "registres").mkdir()
    for date in ("2026-11-01", "2026-12-02"):
        (tmp_path / "listes_blanches" / f"sgp-{date}.csv").write_bytes(SGP)
        (tmp_path / "listes_blanches" / f"psca-{date}.csv").write_bytes(PSCA)
        (tmp_path / "registres" / f"regafi-entites-{date}.csv").write_bytes(REGAFI)
    fin = ["--donnees", str(tmp_path)]
    assert annotation.main(["chercher", "banque", "rivoli", *fin]) == 0
    affiche = capsys.readouterr().out
    assert "Source" in affiche and "données du 02/12/2026" in affiche
    assert annotation.main(["chercher", "inconnu", *fin]) == 0
    assert "Aucun acteur trouvé" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="refusée"):
        annotation.main(["chercher", "rivoli.com", *fin])
    with pytest.raises(SystemExit, match="aucun fichier sgp"):
        annotation.main(["chercher", "rivoli", "--donnees", str(tmp_path / "vide")])
