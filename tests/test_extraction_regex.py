"""Référence par expressions régulières et règles de correction ; aucun appel réseau."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from investment_offer_check import mesure_extraction
from investment_offer_check.correction import attendus, ensemble_correct, forme, wilson
from investment_offer_check.documents import MARQUAGE
from investment_offer_check.extraction_llm import Compteur, Extracteur, FauxModele
from investment_offer_check.extraction_regex import citations, domaine_retenu
from investment_offer_check.fiche import sources_fictives

RACINE = Path(__file__).resolve().parents[1]
REGISTRE = RACINE / "evaluation" / "registre_fictif.toml"
SOURCES = sources_fictives(tomllib.loads(REGISTRE.read_text("utf-8")))


def test_citations_dans_l_ordre_du_document() -> None:
    texte = (
        "Écrivez à contact@offre-exemple.fr, ou allez sur https://www.offre-exemple.fr/compte. "
        "Voir aussi t.me/canal-exemple et le taux de 7.5 %."
    )
    trouvees = [(c.texte, c.courriel) for c in citations(texte)]
    assert trouvees == [
        ("offre-exemple.fr", True),
        ("https://www.offre-exemple.fr/compte", False),
        ("t.me/canal-exemple", False),
    ]


def test_la_reference_ecarte_le_referentiel_et_garde_le_plus_cite() -> None:
    # Le partenaire autorisé est cité trois fois, plus que l'entité qui sollicite : il est
    # écarté, comme le régulateur et la plateforme.
    texte = (
        "Fonds chez banque-elysee-fictive.fr (banque-elysee-fictive.fr, banque-elysee-fictive.fr). "
        "Voir amf-france.org et t.me/canal. Ouvrez votre compte sur livret-azur-fictif.com."
    )
    assert domaine_retenu(texte, SOURCES) == "livret-azur-fictif.com"


def test_egalite_premier_cite_et_rien_a_retenir() -> None:
    texte = "Sites : premier-exemple.fr puis second-exemple.fr."
    assert domaine_retenu(texte, SOURCES) == "premier-exemple.fr"
    assert domaine_retenu("Appelez le 01 23 45 67 89, M. Durand.", SOURCES) is None


@pytest.mark.parametrize(
    ("produits", "acceptes", "correct"),
    [
        ({"a.fr"}, {"a.fr", "a.com"}, True),
        ({"a.fr", "b.fr"}, {"a.fr"}, False),
        (set(), {"a.fr"}, False),
        (set(), set(), True),
        ({"a.fr"}, set(), False),
    ],
)
def test_ensemble_correct(produits: set[str], acceptes: set[str], correct: bool) -> None:
    assert ensemble_correct(produits, acceptes) is correct


def test_formes_comparees() -> None:
    assert forme("https://www.Offre-Exemple.fr/compte?x=1") == "offre-exemple.fr"
    assert forme(["support", "offre-exemple.fr"][1], courriel=True) == "offre-exemple.fr"


def test_attendus_seul_ou_ensemble() -> None:
    seul = {"sollicite": {"nom": "Livret Azur Fictif", "domaine": "www.livret-azur-fictif.com"}}
    assert attendus(seul) == ({"livret-azur-fictif.com"}, {"livretazurfictif"})
    ensemble = {
        "sollicite": {
            "nom": "Azur",
            "noms": ["Livret Azur Fictif", "Groupe Azur Fictif"],
            "domaines": [],
        }
    }
    assert attendus(ensemble) == (set(), {"livretazurfictif", "groupeazurfictif"})


def test_wilson() -> None:
    bas, haut = wilson(10, 10)
    assert round(bas, 4) == 0.7225 and round(haut, 4) == 1.0
    bas, haut = wilson(0, 10)
    assert bas == 0.0 and round(haut, 4) == 0.2775


def test_mesure_sans_appel(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    corps = (
        "Livret Azur Fictif. Notre partenaire Banque Élysée Fictive, banque-elysee-fictive.fr, "
        "garde vos fonds. Ouvrez un compte sur livret-azur-fictif.com, "
        "écrivez à aide@livret-azur-fictif.com."
    )
    reponse = json.dumps(
        {
            "entites": [
                {
                    "nom": "Livret Azur Fictif",
                    "role": "sollicite",
                    "domaines": ["livret-azur-fictif.com"],
                    "courriels": ["aide@livret-azur-fictif.com"],
                    "agrements": [],
                    "citation": "Ouvrez un compte",
                },
                {
                    "nom": "Banque Élysée Fictive",
                    # Erreur du modèle : le partenaire est classé parmi les entités qui sollicitent.
                    "role": "sollicite",
                    "domaines": ["banque-elysee-fictive.fr"],
                    "courriels": [],
                    "agrements": [],
                    "citation": "Notre partenaire",
                },
            ],
            "liens_raccourcis": [],
        }
    )
    donnees = tmp_path / "data"
    modele = FauxModele(lambda _: reponse)
    extracteur = Extracteur(
        modele, donnees / "llm" / "cache", Compteur(donnees / "c", modele.nom, 10, 0.0)
    )
    extracteur.extraire(corps)
    document = {
        "id": "d1",
        "modele": "t1",
        "texte": f"{MARQUAGE} – d1\n{corps}",
        "attendu": {
            "sollicite": {"nom": "Livret Azur Fictif", "domaine": "livret-azur-fictif.com"}
        },
    }
    chemin = tmp_path / "jeu.jsonl"
    chemin.write_text(json.dumps(document) + "\n", encoding="utf-8")
    code = mesure_extraction.main(
        [
            "--documents",
            str(chemin),
            "--modele",
            "faux-modele",
            "--registre",
            str(REGISTRE),
            "--donnees",
            str(donnees),
        ]
    )
    assert code == 0
    resultat = json.loads(
        (donnees / "mesures" / "comparaison-extraction-jeu-faux-modele-consignes2.json").read_text(
            "utf-8"
        )
    )
    ligne = resultat["documents"][0]
    assert ligne["regex_correct"] and not ligne["modele_correct"] and not ligne["nom_correct"]
    assert resultat["resume"]["regex_seule_reussit"] == 1
    assert "le modèle dépasse la référence : non" in capsys.readouterr().out
    assert modele.appels == 1  # seulement l'appel de préparation du cache


def test_mesure_arretee_si_une_reponse_manque(tmp_path: Path) -> None:
    document = {
        "id": "d1",
        "texte": "Texte absent du cache.",
        "attendu": {"sollicite": {"nom": "X", "domaine": "x-exemple.fr"}},
    }
    chemin = tmp_path / "jeu.jsonl"
    chemin.write_text(json.dumps(document) + "\n", encoding="utf-8")
    arguments = ["--documents", str(chemin), "--registre", str(REGISTRE)]
    assert mesure_extraction.main(arguments + ["--donnees", str(tmp_path / "data")]) == 2
