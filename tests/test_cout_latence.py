"""Durée et coût par analyse, sur des fiches et des traces fabriquées ; aucun appel."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from investment_offer_check import cout_latence
from investment_offer_check.cout_latence import bilan, centile


def _appel(entree: int, sortie: int, reflexion: int = 0, duree: float = 1.0) -> dict[str, object]:
    return {
        "modele": "gemini-3.5-flash-lite",
        "jetons_entree": entree,
        "jetons_sortie": sortie,
        "jetons_reflexion": reflexion,
        "duree_s": duree,
    }


def test_centile_rang_le_plus_proche() -> None:
    valeurs = list(range(1, 21))  # 1 à 20
    assert centile(valeurs, 95) == 19
    assert centile(valeurs, 50) == 10
    assert centile([7.0], 95) == 7.0


def test_cout_reflexion_comptee_en_sortie() -> None:
    resume = bilan([_appel(1_000_000, 0), _appel(0, 600_000, reflexion=400_000)], [1.0, 2.0])
    assert resume["cout_dollars"]["maximum"] == pytest.approx(2.50)  # type: ignore[index]
    assert resume["cout_dollars"]["total"] == pytest.approx(2.80)  # type: ignore[index]
    assert resume["jetons_reflexion_non_nuls"] == 1
    # Moyenne 1,40 $ par analyse : 1 000 par jour pendant 365 jours.
    assert resume["scenarios_par_an_dollars"]["1000"] == 511_000  # type: ignore[index]


def test_un_seul_modele() -> None:
    autre = {**_appel(1, 1), "modele": "autre"}
    with pytest.raises(ValueError, match="un seul modèle"):
        bilan([_appel(1, 1), autre], [1.0, 1.0])


def _ecrire(dossier: Path, appels: int, verifications: int) -> tuple[Path, Path]:
    fiches = dossier / "fiches-essai.jsonl"
    fiches.write_text(
        "".join(json.dumps({"appel": _appel(1000, 200, duree=1.5)}) + "\n" for _ in range(appels)),
        encoding="utf-8",
    )
    etapes = [{"nom": "verifier_entites", "debut_ns": 0, "fin_ns": 2_000_000}] * verifications
    etapes += [{"nom": "nettoyer_document", "debut_ns": 0, "fin_ns": 1}]
    traces = dossier / "traces.jsonl"
    traces.write_text("".join(json.dumps(e) + "\n" for e in etapes), encoding="utf-8")
    return fiches, traces


def test_ligne_de_commande(tmp_path: Path) -> None:
    fiches, traces = _ecrire(tmp_path, 3, 3)
    assert cout_latence.main(["--fiches", str(fiches), "--traces", str(traces)]) == 0
    resume = json.loads((tmp_path / "cout-latence-essai.json").read_text("utf-8"))
    assert resume["analyses"] == 3
    assert resume["duree_verification_ms"]["mediane"] == 2.0
    assert resume["duree_modele_s"]["centile_95"] == 1.5


def test_fiches_et_traces_de_passes_differentes(tmp_path: Path) -> None:
    fiches, traces = _ecrire(tmp_path, 3, 2)
    with pytest.raises(ValueError, match="même passe"):
        cout_latence.main(["--fiches", str(fiches), "--traces", str(traces)])
