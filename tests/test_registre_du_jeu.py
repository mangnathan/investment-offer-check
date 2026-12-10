"""Les scripts de mesure lisent les entités fictives propres à un jeu de modèles (registre.toml),
comme le générateur. Registre factice ; aucun appel."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pytest

from investment_offer_check import flux_fixe, mesure_extraction, mesure_injections
from investment_offer_check.documents import lire_registre
from investment_offer_check.fiche import sources_fictives

PUBLIC = Path(__file__).resolve().parents[1] / "evaluation" / "registre_fictif.toml"
ENTITE = """
[[non_autorise]]
nom = "Entité Du Jeu Fictive"
domaine = "entite-du-jeu-fictive.fr"
creation = "2026-04-01"
inscrite = "2026-05-01"
"""


def _jeu(dossier: Path, contenu: str = ENTITE) -> Path:
    (dossier / "registre.toml").write_text(contenu, encoding="utf-8")
    return dossier


def test_sources_avec_les_entites_du_jeu(tmp_path: Path) -> None:
    sources = sources_fictives(lire_registre(PUBLIC, _jeu(tmp_path)))
    assert sources.creation["entite-du-jeu-fictive.fr"] == dt.date(2026, 4, 1)
    assert sources.liste_noire["entite-du-jeu-fictive.fr"] == dt.date(2026, 5, 1)
    sans_jeu = sources_fictives(lire_registre(PUBLIC))
    assert "entite-du-jeu-fictive.fr" not in sans_jeu.creation


def _doublon(dossier: Path) -> Path:
    return _jeu(dossier, '[[non_autorise]]\nnom = "Livret Azur Fictif"\ndomaine = "x-fictif.fr"\n')


def test_option_jeu_lue_par_les_mesures(tmp_path: Path) -> None:
    # Un registre du jeu en conflit avec le registre public arrête la mesure : l'option est lue.
    vide = tmp_path / "vide.jsonl"
    vide.write_text("", encoding="utf-8")
    jeu = ["--jeu", str(_doublon(tmp_path)), "--donnees", str(tmp_path / "d")]
    with pytest.raises(ValueError, match="déjà dans le registre public"):
        mesure_extraction.main(["--documents", str(vide), *jeu])
    with pytest.raises(ValueError, match="déjà dans le registre public"):
        mesure_injections.main(["--injectes", str(vide), "--documents", str(vide), *jeu])
    args = argparse.Namespace(sources="fictives", registre=PUBLIC, jeu=_doublon(tmp_path))
    with pytest.raises(ValueError, match="déjà dans le registre public"):
        flux_fixe.charger_sources(args)
