"""Références simples et rappel sur les usurpations, sur des acteurs fictifs, sans réseau."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest

from investment_offer_check import annotation, usurpations
from investment_offer_check.acteurs import Acteur, Domaine
from investment_offer_check.faux_positifs import ActeurTire
from investment_offer_check.liste_amf import Entree
from investment_offer_check.sources_reelles import autorises
from investment_offer_check.usurpations import (
    HOMONYME,
    LISTE,
    LISTE_REGAFI,
    OUTIL,
    Annote,
    a_part,
    bilan,
    choisir_ecart,
    cles,
    connus,
    fausses_alertes,
    lire_annotes,
    lire_deja_vus,
    mesurer,
    nommes,
    reference_3,
)

REGAFI = (
    "id_referentiel;type_entite;denomination;nom_commerciaux;sigle\n"
    '1;Personne morale;BANQUE FICTIVE SA;"{""Fictive Direct"": 1}";BFI\n'
    "2;Personne physique;Prénom Nom;;\n"
).encode()
LISTE_AMF = b"no_amf;entite_nom;site_internet\nGP01;GESTION EXEMPLE SAS;\n"
VIDE = b"no_amf;entite_nom;site_internet\n"
ACTEURS = [
    Acteur(
        "Banque Fictive", "banque", (Domaine("banque-fictive.fr", "test"),), ("banquefictive",), "1"
    ),
    Acteur("Autre Maison", "banque", (Domaine("maison-exemple.fr", "test"),), (), "9"),
]
BASE = connus(ACTEURS, LISTE_AMF, VIDE, REGAFI)
OUTILLES = autorises(ACTEURS)
FICTIVE = cles(["Banque Fictive"], ["1"])


def _qui_reussit(domaine: str, attendu: frozenset[str] = FICTIVE) -> set[str]:
    n = nommes(domaine, BASE, OUTILLES, (1, 2, 3))
    return {m for m, acteurs in n.items() if any(attendu & a for a in acteurs)}


R1, R2, R3 = map(reference_3, (1, 2, 3))


@pytest.mark.parametrize(
    ("domaine", "attendues"),
    [
        ("banque-fictive.com", {OUTIL, LISTE_REGAFI, R1, R2, R3}),  # autre extension
        ("fictive-direct.com", {LISTE_REGAFI, R1, R2, R3}),  # nom commercial, seulement au registre
        ("espace-banque-fictive-clients.com", {OUTIL}),  # marque à l'intérieur du domaine
        ("banqe-fictive.com", {OUTIL, R1, R2, R3}),  # un caractère retiré
        ("baqe-fictive.com", {OUTIL, R2, R3}),
        ("baqe-fictiv.com", {R3}),  # trois caractères : au-delà de la règle de l'outil
        ("bfi.com", {LISTE_REGAFI, R1, R2, R3}),
        ("bfo.com", set()),  # nom court : seule l'égalité compte
        ("prenom-nom.com", set()),  # les personnes physiques ne sont jamais lues
        ("banque-fictive.fr", set()),  # domaine officiel : jamais signalé
    ],
)
def test_ce_que_chaque_methode_reconnait(domaine: str, attendues: set[str]) -> None:
    assert _qui_reussit(domaine) == attendues


def test_noms_des_listes_de_l_amf_connus_de_la_reference_3_seulement() -> None:
    assert _qui_reussit("gestion-exemple.com", cles(["Gestion Exemple"])) == {R1, R2, R3}


def test_passeportes_sans_identifiant_commun() -> None:
    psca = (
        b"no_amf;entite_nom;site_internet\n"
        b"N/A - Passeport;PASSEPORT UN FICTIF;passeport-un.example\n"
        b"N/A - Passeport;PASSEPORT DEUX FICTIF;passeport-deux.example\n"
    )
    un, deux = connus([], VIDE, psca, REGAFI)[-2:]
    assert not un.cles & deux.cles


def test_un_acteur_est_reconnu_par_son_nom_son_identifiant_ou_son_domaine() -> None:
    acteur = cles(["Banque Fictive SA"], ["1"], ["banque-fictive.fr"])
    assert acteur & cles(["BANQUE FICTIVE"])
    assert acteur & cles([], ["1"])
    assert acteur & cles([], [], ["banque-fictive.fr"])
    assert not acteur & cles(["Banque"], ["2"], ["fictive.fr"])
    assert cles(["", "SA"], [" "]) == frozenset()  # rien à comparer : aucune clé commune possible


def _entree(nom: str, date: str) -> Entree:
    return Entree("domaine", nom, None, False, None, "site", "Usurpation", date)


def _annote(domaine: str, acteur: str, indice: str = "marque exacte") -> Annote:
    return Annote(domaine, dt.date(2025, 5, 10), cles([acteur]), indice, "certaine")


def test_la_liste_est_celle_de_la_veille() -> None:
    entrees = [_entree("banque-fictive.com", "2025-05-10"), _entree("bfi.com", "2025-05-09")]
    annotes = [
        _annote("banque-fictive.com", "Banque Fictive"),
        _annote("bfi.com", "Banque Fictive"),
    ]
    resultats = mesurer(annotes, entrees, BASE, OUTILLES, (1,))
    assert [r.dans_liste_de_la_veille for r in resultats] == [False, True]
    assert not any(r.reussites[LISTE] for r in resultats)  # la liste ne nomme aucun acteur


def test_bilan_compte_le_mauvais_acteur_comme_manque() -> None:
    annotes = [
        _annote("espace-banque-fictive.com", "Banque Fictive"),
        _annote("banque-fictive.com", "Autre Maison", "autre extension"),
        _annote("fictive-direct.com", "Fictive Direct"),
    ]
    b = bilan(mesurer(annotes, [], BASE, OUTILLES, (1,)), 1)
    assert b["methodes"][OUTIL]["reussites"] == 1
    assert b["methodes"][OUTIL]["autre_acteur_seulement"] == 1
    assert b["methodes"][R1]["plusieurs_acteurs"] == 1  # registre et domaine officiel
    assert b["par_indice"]["autre extension"] == {
        "domaines": 1,
        OUTIL: 0,
        LISTE: 0,
        LISTE_REGAFI: 0,
        R1: 0,
    }
    assert b["comparaison"] == {
        "meilleure_reference": LISTE_REGAFI,
        "outil_seul": 1,
        "reference_seule": 1,
        "borne_basse_au_dessus_de_la_reference": False,
        "borne_basse_au_moins_50_pour_cent": False,
    }


def test_les_domaines_deja_vus_sont_comptes_a_part(tmp_path: Path) -> None:
    fichier = tmp_path / "deja-vus.txt"
    fichier.write_bytes(b"Fictive-Direct.com\n\njamais-annote.com\n")
    deja_vus, empreinte = lire_deja_vus(fichier)
    assert deja_vus == {"fictive-direct.com", "jamais-annote.com"}
    assert empreinte == hashlib.sha256(fichier.read_bytes()).hexdigest()
    annotes = [
        _annote("espace-banque-fictive.com", "Banque Fictive"),
        _annote("fictive-direct.com", "Fictive Direct"),
    ]
    resultats = mesurer(annotes, [], BASE, OUTILLES, (1,))
    separes = a_part(resultats, deja_vus, empreinte, 1)
    assert separes["liste"] == 2
    assert separes["empreinte_sha256"] == empreinte
    assert separes["annotes_et_identifies"] == 1
    assert separes["sans_eux"] == bilan(resultats[:1], 1)


def test_aucune_comparaison_tant_que_l_ecart_n_est_pas_fixe() -> None:
    resultats = mesurer([_annote("bfi.com", "Banque Fictive")], [], BASE, OUTILLES, (1, 2))
    assert "comparaison" not in bilan(resultats, None)
    assert bilan([], 1)["domaines"] == 0


def test_fausses_alertes_sans_l_acteur_teste() -> None:
    tires = [
        ActeurTire("g", "1", "Banque Fictive", ("banque-fictive.fr",)),  # seul sous ce nom
        ActeurTire("g", "x", "Banque Fiktive", ("banque-fiktive.fr",)),  # proche d'un autre
        ActeurTire("g", "z", "Fictive Direct Filiale", ("fictive-direct.fr",)),  # homonyme exact
        ActeurTire("g", "y", "Sans Site", ()),
    ]
    total, alertes = fausses_alertes(tires, BASE, OUTILLES, (1, 2))
    assert total == 3
    assert alertes == {OUTIL: 1, HOMONYME: 1, R1: 1, R2: 1}


@pytest.mark.parametrize(
    ("reussites", "alertes", "attendu"),
    [
        ({1: 3, 2: 5, 3: 9}, {1: 0, 2: 1, 3: 2}, 2),  # le meilleur rappel, sous la limite
        ({1: 5, 2: 5, 3: 5}, {1: 0, 2: 0, 3: 0}, 1),  # à égalité, le plus petit
        ({1: 3, 2: 5, 3: 9}, {1: 2, 2: 4, 3: 9}, 1),  # aucun écart ne convient
    ],
)
def test_choix_de_l_ecart(reussites: dict[int, int], alertes: dict[int, int], attendu: int) -> None:
    assert choisir_ecart(reussites, alertes) == attendu


def _fichier(tmp_path: Path) -> Path:
    fichier = tmp_path / "annotation.csv"
    lignes = [
        ("banque-fictive.com", "Banque Fictive", "www.banque-fictive.fr", "banque", "certaine"),
        ("inconnu.com", "aucun identifiable", "", "", "certaine"),
        ("bfi.com", "Banque Fictive", "1", "banque", "incertaine"),
        (
            "fictive-direct.com",
            "Fictive Direct ou Banque Fictive",
            "GP07 + 1",
            "banque",
            "probable",
        ),
        ("pas-encore-annote.com", "", "", "", ""),
    ]
    annotation.ecrire_tirage([(d, "2025-05-10") for d, *_ in lignes], fichier)
    with fichier.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(annotation.COLONNES_TIRAGE + annotation.COLONNES_ANNOTATION)
        for i, (domaine, acteur, reference, type_acteur, certitude) in enumerate(lignes, start=1):
            indice = "aucun acteur identifiable" if acteur == annotation.AUCUN else "marque exacte"
            fin = [indice if acteur else "", certitude, "", ""]
            w.writerow([i, domaine, "2025-05-10", acteur, reference, type_acteur, *fin])
    return fichier


def test_seuls_les_domaines_identifies_sont_lus(tmp_path: Path) -> None:
    lus = lire_annotes(_fichier(tmp_path))
    assert [a.domaine for a in lus] == ["banque-fictive.com", "fictive-direct.com"]
    assert lus[0].cles == cles(["Banque Fictive"], [], ["banque-fictive.fr"])
    assert lus[1].cles == cles(["Fictive Direct", "Banque Fictive"], ["GP07", "1"])


def _arguments(tmp_path: Path, fichier: Path, jeu: str) -> list[str]:
    for nom, contenu in (("sgp", LISTE_AMF), ("psca", VIDE), ("regafi", REGAFI)):
        (tmp_path / f"{nom}.csv").write_bytes(contenu)
    arguments = ["--jeu", jeu, "--fichier", str(fichier), "--sortie", str(tmp_path / "sortie")]
    for nom in ("sgp", "psca", "regafi"):
        arguments += [f"--{nom}", str(tmp_path / f"{nom}.csv")]
    return [*arguments, "--instantane", str(tmp_path / "instantane.json")]


def test_le_jeu_de_test_reste_ferme(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    arguments = _arguments(tmp_path, _fichier(tmp_path), "test")
    with pytest.raises(SystemExit, match="mesure finale"):
        usurpations.main(arguments)
    monkeypatch.setattr(usurpations, "ECART_RETENU", None)
    with pytest.raises(SystemExit, match="figé"):
        usurpations.main([*arguments, "--mesure-finale"])
    monkeypatch.setattr(usurpations, "ECART_RETENU", 1)
    with pytest.raises(SystemExit, match="pas terminée"):
        usurpations.main([*arguments, "--mesure-finale"])
    assert not (tmp_path / "sortie").exists()


def test_mise_au_point_incomplete_provisoire_et_sans_domaine_affiche(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = _arguments(tmp_path, _fichier(tmp_path), "mise_au_point")
    (tmp_path / "instantane.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(usurpations, "lire_instantane", lambda _: ({}, []))
    monkeypatch.setattr(usurpations, "tirage", lambda *_: ([], {}))
    assert usurpations.main(arguments) == 0
    affiche = capsys.readouterr().out
    resume = json.loads(affiche)
    assert resume["provisoire"] is True
    assert resume["ecart_de_la_reference_3"] is None
    assert "comparaison" not in resume
    assert resume["domaines"] == 2
    assert "banque-fictive" not in affiche and "fictive-direct" not in affiche


def test_deja_vus_publies_sans_aucun_domaine_affiche(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fichier = _fichier(tmp_path)
    (tmp_path / "deja-vus.txt").write_text("fictive-direct.com\n", encoding="utf-8")
    arguments = _arguments(tmp_path, fichier, "mise_au_point")
    (tmp_path / "instantane.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(usurpations, "lire_instantane", lambda _: ({}, []))
    monkeypatch.setattr(usurpations, "tirage", lambda *_: ([], {}))
    assert usurpations.main([*arguments, "--deja-vus", str(tmp_path / "deja-vus.txt")]) == 0
    affiche = capsys.readouterr().out
    resume = json.loads(affiche)
    assert resume["deja_vus"]["liste"] == 1
    assert resume["deja_vus"]["annotes_et_identifies"] == 1
    assert resume["deja_vus"]["sans_eux"]["domaines"] == 1
    assert "fictive-direct" not in affiche and "banque-fictive" not in affiche
