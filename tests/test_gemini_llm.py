"""Client Gemini : lecture de la clé seulement, sans appel ni bibliothèque de Google en CI."""

from __future__ import annotations

from pathlib import Path

import pytest

from investment_offer_check.gemini_llm import lire_cle


def test_cle_lue_dans_l_environnement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "cle-fictive-env")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=cle-fictive-fichier\n", "utf-8")
    assert lire_cle(tmp_path) == "cle-fictive-env"


def test_cle_lue_dans_le_fichier_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / ".env").write_text('AUTRE=1\nGEMINI_API_KEY="cle-fictive-fichier"\n', "utf-8")
    assert lire_cle(tmp_path) == "cle-fictive-fichier"


def test_cle_absente_sans_afficher_de_valeur(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="absente"):
        lire_cle(tmp_path)
