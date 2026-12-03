"""Commande d'extraction, en mode hors ligne seulement : aucun appel au modèle."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from investment_offer_check import lancer_extraction_llm
from investment_offer_check.documents import MARQUAGE, nettoyer_marquage
from investment_offer_check.extraction_llm import Compteur, Extracteur, FauxModele

TEXTE = f"{MARQUAGE} – d1\nVoici notre offre Livret Azur Fictif sur livret-azur-fictif.com.\n"
REPONSE = json.dumps(
    {
        "entites": [
            {
                "nom": "Livret Azur Fictif",
                "role": "sollicite",
                "domaines": ["livret-azur-fictif.com"],
                "courriels": [],
                "agrements": [],
                "citation": "Voici notre offre Livret Azur Fictif",
            }
        ],
        "liens_raccourcis": [],
    }
)


def _documents(dossier: Path) -> Path:
    chemin = dossier / "jeu.jsonl"
    lignes = [{"id": "d1", "texte": TEXTE}, {"id": "d2", "texte": TEXTE + "Autre version.\n"}]
    chemin.write_text("\n".join(json.dumps(x) for x in lignes) + "\n", "utf-8")
    return chemin


def test_relance_hors_ligne_depuis_le_cache(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documents = _documents(tmp_path)
    donnees = tmp_path / "data"
    compteur = Compteur(donnees / "c", "faux-modele", 10, 0.0)
    extracteur = Extracteur(FauxModele(lambda _: REPONSE), donnees / "llm" / "cache", compteur)
    extracteur.extraire(nettoyer_marquage(TEXTE))  # seul le premier document est en cache
    arguments = ["--documents", str(documents), "--modele", "faux-modele", "--hors-ligne"]
    code = lancer_extraction_llm.main(arguments + ["--donnees", str(donnees)])
    assert code == 2  # le second document n'est pas en cache : arrêt sans appel
    sortie = capsys.readouterr().out
    assert sortie.startswith("1 documents traités sur 2, 0 appels au modèle, 0 sans entité")
    assert "arrêt" in sortie
    resultats = (donnees / "mesures" / "extraction-jeu-faux-modele-consignes2.jsonl").read_text(
        "utf-8"
    )
    assert MARQUAGE not in resultats and "Autre version" not in resultats  # jamais le texte
