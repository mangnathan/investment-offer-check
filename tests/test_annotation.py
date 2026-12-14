"""Tirage et suivi de l'annotation : noms fictifs seulement, aucun appel réseau."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest

from investment_offer_check import annotation
from investment_offer_check.annotation import (
    COLONNES_ANNOTATION,
    COLONNES_TIRAGE,
    JEUX,
    AnnotationError,
    chemin_controle,
    domaines_eligibles,
    ecrire_controle,
    ecrire_tirage,
    etat,
    ordre,
)
from investment_offer_check.liste_amf import lire_csv

CSV = (
    b"nom;categorie;date_inscription\n"
    b"banque-fictive-invest.com;Usurpation;2025-03-01\n"
    b"contact@banque-fictive-invest.com;Usurpation;2025-03-01\n"
    b"assureur-fictif-placements.com;Usurpation;2026-02-01\n"
    b"ancien-clone-fictif.com;Usurpation;2024-05-01\n"
    b"ancien-clone-fictif.com;Usurpation;2026-06-01\n"
    b"faux-agent-fictif.com;Usurpation_AMF;2026-03-01\n"
    b"double-fictif.com;Usurpation|Usurpation_AMF;2026-03-02\n"
    b"plateforme-fictive.com;Forex;2026-03-03\n"
    b"conseiller@gmail.com;Usurpation;2026-03-04\n"
    b"exclu-fictif.com;Usurpation;2026-04-01\n"
    b"tardif-fictif.com;Usurpation;2026-11-28\n"
)


def _eligibles() -> dict[str, str]:
    return domaines_eligibles(lire_csv(CSV).entrees, {"exclu-fictif.com"})


def test_domaines_eligibles() -> None:
    assert _eligibles() == {
        "banque-fictive-invest.com": "2025-03-01",  # site et courriel : une seule fois
        "assureur-fictif-placements.com": "2026-02-01",
        "ancien-clone-fictif.com": "2024-05-01",  # la première inscription décide
        "tardif-fictif.com": "2026-11-28",
    }


def test_premiere_inscription_decide_du_jeu() -> None:
    test = [d for d, _ in ordre(_eligibles(), JEUX["test"])]
    mise_au_point = [d for d, _ in ordre(_eligibles(), JEUX["mise_au_point"])]
    assert "ancien-clone-fictif.com" in mise_au_point
    assert "ancien-clone-fictif.com" not in test
    assert test == ["assureur-fictif-placements.com"]  # inscrit après le 27/11 : hors test


def test_ordre_reproductible_et_dependant_de_la_graine() -> None:
    domaines = {f"clone-{i:03d}-fictif.com": "2025-01-01" for i in range(50)}
    jeu = JEUX["mise_au_point"]
    assert ordre(domaines, jeu) == ordre(domaines, jeu)
    autre = annotation.Jeu(jeu.graine + 1, jeu.du, jeu.au, jeu.objectif)
    assert ordre(domaines, jeu) != ordre(domaines, autre)
    assert sorted(ordre(domaines, jeu)) == sorted(domaines.items())


def test_tirage_ecrit_une_seule_fois(tmp_path: Path) -> None:
    sortie = tmp_path / "mise-au-point.csv"
    ecrire_tirage([("a-fictif.com", "2025-01-01")], sortie)
    with sortie.open(encoding="utf-8", newline="") as f:
        lignes = list(csv.reader(f))
    assert tuple(lignes[0]) == COLONNES_TIRAGE + COLONNES_ANNOTATION
    assert lignes[1][:3] == ["1", "a-fictif.com", "2025-01-01"]
    with pytest.raises(AnnotationError):
        ecrire_tirage([("b-fictif.com", "2025-01-01")], sortie)


def _fichier(tmp_path: Path, annotations: list[dict[str, str]], total: int = 5) -> Path:
    chemin = tmp_path / "annotations.csv"
    with chemin.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLONNES_TIRAGE + COLONNES_ANNOTATION, lineterminator="\n")
        w.writeheader()
        for i in range(total):
            ligne = {
                "rang": str(i + 1),
                "domaine": f"d{i}-fictif.com",
                "date_inscription": "2025-01-01",
            }
            ligne |= annotations[i] if i < len(annotations) else {}
            w.writerow(ligne)
    ecrire_controle([f"d{i}-fictif.com" for i in range(total)], chemin)
    return chemin


IDENTIFIE = {
    "acteur_imite": "Banque Fictive",
    "type_acteur": "banque",
    "indice": "marque exacte",
    "certitude": "certaine",
    "secondes": "95",
}
AUCUN = {
    "acteur_imite": "aucun identifiable",
    "indice": "aucun acteur identifiable",
    "certitude": "certaine",
}
INCERTAIN = IDENTIFIE | {
    "acteur_imite": "Banque Fictive ou Assureur Fictif",
    "certitude": "incertaine",
}


def test_etat_compte_les_identifies_seulement(tmp_path: Path) -> None:
    fichier = _fichier(
        tmp_path, [IDENTIFIE, AUCUN, INCERTAIN, IDENTIFIE | {"certitude": "probable"}]
    )
    resultat = etat(fichier, objectif=2)
    assert (resultat.annotes, resultat.identifies, resultat.a_part) == (4, 2, 2)
    assert resultat.atteint


def test_epuisement_avant_l_objectif(tmp_path: Path) -> None:
    resultat = etat(_fichier(tmp_path, [AUCUN] * 3, total=3), objectif=50)
    assert resultat.identifies == 0 and resultat.atteint  # tous les domaines disponibles annotés


@pytest.mark.parametrize(
    "annotations",
    [
        [IDENTIFIE, {}, IDENTIFIE],  # domaine sauté
        [IDENTIFIE | {"certitude": "sûre"}],
        [IDENTIFIE | {"indice": "ressemblance"}],
        [IDENTIFIE | {"type_acteur": ""}],
        [IDENTIFIE | {"secondes": "1 min"}],
        [AUCUN | {"indice": "marque exacte"}],
        [{"remarque": "commencé"}],  # annotée sans acteur
    ],
)
def test_fichier_non_conforme_refuse(tmp_path: Path, annotations: list[dict[str, str]]) -> None:
    with pytest.raises(AnnotationError):
        etat(_fichier(tmp_path, annotations), objectif=10)


def test_ordre_du_tirage_modifie_refuse(tmp_path: Path) -> None:
    fichier = _fichier(tmp_path, [IDENTIFIE])
    texte = fichier.read_text("utf-8").replace("\n1,", "\n2,", 1)
    fichier.write_text(texte, "utf-8")
    with pytest.raises(AnnotationError):
        etat(fichier, objectif=10)


def test_commandes_n_affichent_aucun_domaine(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    liste = tmp_path / "liste.csv"
    liste.write_bytes(CSV)
    exclus = tmp_path / "exclus.txt"
    exclus.write_bytes(b"exclu-fictif.com\n")
    monkeypatch.setattr(annotation, "domaines_exclus", lambda _: {"exclu-fictif.com"})
    sortie = tmp_path / "mise-au-point.csv"
    arguments = ["tirer", "--jeu", "mise_au_point", "--liste", str(liste), "--exclus", str(exclus)]
    assert annotation.main(arguments + ["--sortie", str(sortie)]) == 0
    assert annotation.main(["etat", "--jeu", "mise_au_point", "--fichier", str(sortie)]) == 0
    sortie_texte = capsys.readouterr().out
    assert "fictif" not in sortie_texte
    assert "2 domaines rangés" in sortie_texte
    assert "(objectif 50)" in sortie_texte


def test_objectif_de_50_domaines_pour_les_deux_jeux() -> None:
    assert {nom: jeu.objectif for nom, jeu in JEUX.items()} == {"mise_au_point": 50, "test": 50}


def _version_excel(fichier: Path) -> Path:
    """Ce qu'Excel en français enregistre en « CSV UTF-8 » : marque d'en-tête, points-virgules."""
    texte = fichier.read_text("utf-8")
    excel = fichier.with_name("excel.csv")
    excel.write_bytes(b"\xef\xbb\xbf" + texte.replace(",", ";").replace("\n", "\r\n").encode())
    shutil.copy(chemin_controle(fichier), chemin_controle(excel))
    return excel


def test_fichier_enregistre_par_excel_accepte(tmp_path: Path) -> None:
    annotations = [IDENTIFIE | {"type_acteur": "société de gestion"}, AUCUN]
    resultat = etat(_version_excel(_fichier(tmp_path, annotations)), objectif=10)
    assert (resultat.annotes, resultat.identifies, resultat.a_part) == (2, 1, 1)


def test_fichier_excel_non_conforme_toujours_refuse(tmp_path: Path) -> None:
    with pytest.raises(AnnotationError):
        etat(_version_excel(_fichier(tmp_path, [IDENTIFIE, {}, IDENTIFIE])), objectif=10)


def test_encodage_autre_que_utf8_refuse_avec_la_marche_a_suivre(tmp_path: Path) -> None:
    fichier = _fichier(tmp_path, [IDENTIFIE | {"type_acteur": "société de gestion"}])
    ancien = fichier.with_name("ancien.csv")
    ancien.write_bytes(fichier.read_text("utf-8").encode("cp1252"))
    with pytest.raises(AnnotationError, match="CSV UTF-8"):
        etat(ancien, objectif=10)


def test_tirage_ecrit_son_fichier_de_controle(tmp_path: Path) -> None:
    sortie = tmp_path / "jeu.csv"
    ecrire_tirage([("a-fictif.com", "2025-01-01"), ("b-fictif.com", "2025-01-02")], sortie)
    assert chemin_controle(sortie).exists()
    assert etat(sortie, objectif=10).disponibles == 2


def test_fichier_tronque_refuse(tmp_path: Path) -> None:
    fichier = _fichier(tmp_path, [IDENTIFIE], total=5)
    lignes = fichier.read_text("utf-8").splitlines(keepends=True)
    fichier.write_text("".join(lignes[:3]), "utf-8")  # un tableur n'a gardé que 2 lignes
    with pytest.raises(AnnotationError, match="tronqué"):
        etat(fichier, objectif=10)


def test_fichier_trie_autrement_refuse(tmp_path: Path) -> None:
    fichier = _fichier(tmp_path, [], total=3)
    lignes = fichier.read_text("utf-8").splitlines(keepends=True)
    echange = [
        lignes[0],
        lignes[1].replace("d0-", "d2-"),
        lignes[2],
        lignes[3].replace("d2-", "d0-"),
    ]
    fichier.write_text("".join(echange), "utf-8")
    with pytest.raises(AnnotationError, match="ordre"):
        etat(fichier, objectif=10)


def test_fichier_de_controle_absent_refuse(tmp_path: Path) -> None:
    fichier = _fichier(tmp_path, [IDENTIFIE])
    chemin_controle(fichier).unlink()
    with pytest.raises(AnnotationError, match="contrôle"):
        etat(fichier, objectif=10)
