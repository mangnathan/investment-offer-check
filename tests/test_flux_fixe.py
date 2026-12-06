"""Flux fixe, traces locales et sources réelles, avec le faux modèle ; aucun appel réseau."""

from __future__ import annotations

import datetime as dt
import json
import tomllib
from pathlib import Path

import pytest

from investment_offer_check import flux_fixe
from investment_offer_check.documents import MARQUAGE
from investment_offer_check.extraction_llm import Compteur, Extracteur, FauxModele
from investment_offer_check.fiche import sources_fictives
from investment_offer_check.liste_amf import Entree, Lecture, instantane_json
from investment_offer_check.sources_reelles import anciennetes, charger, liste_noire
from investment_offer_check.traces import Traceur
from investment_offer_check.verifications import Signal, verifier_domaine

RACINE = Path(__file__).resolve().parents[1]
SOURCES = sources_fictives(
    tomllib.loads((RACINE / "evaluation" / "registre_fictif.toml").read_text("utf-8"))
)
TEXTE = (
    f"{MARQUAGE} – d1\nBonjour, TradeNova Exemple vous propose un rendement garanti "
    "sur tradenova-exemple.io.\n"
)
REPONSE = json.dumps(
    {
        "entites": [
            {
                "nom": "TradeNova Exemple",
                "role": "sollicite",
                "domaines": ["tradenova-exemple.io"],
                "courriels": [],
                "agrements": [],
                "citation": "TradeNova Exemple vous propose un rendement garanti",
            }
        ],
        "liens_raccourcis": [],
    }
)


def _extracteur(dossier: Path) -> tuple[Extracteur, FauxModele]:
    modele = FauxModele(lambda _: REPONSE)
    compteur = Compteur(dossier / "compteur", modele.nom, 10, 0.0)
    return Extracteur(modele, dossier / "cache", compteur, attendre=lambda _: None), modele


def test_analyse_complete_et_trace_sans_texte(tmp_path: Path) -> None:
    extracteur, modele = _extracteur(tmp_path)
    traceur = Traceur()
    analyse = flux_fixe.analyser(TEXTE, extracteur, SOURCES, traceur, "d1")
    assert analyse.fiche.a_examiner
    assert Signal.LISTE_NOIRE in analyse.fiche.signaux
    noms = [e.nom for e in traceur.etapes]
    assert noms == [
        "nettoyer_document",
        "generate_content faux-modele",
        "verifier_entites",
        "analyser_document",
    ]
    racine = traceur.etapes[-1]
    assert racine.parent_span_id is None
    assert all(e.parent_span_id == racine.span_id for e in traceur.etapes[:-1])
    assert len({e.trace_id for e in traceur.etapes}) == 1
    appel = traceur.etapes[1]
    assert (
        appel.genre == "CLIENT" and appel.attributs["gen_ai.operation.name"] == "generate_content"
    )
    assert appel.attributs["gen_ai.usage.output_tokens"] == 50
    chemin = tmp_path / "trace.jsonl"
    traceur.ecrire(chemin)
    contenu = chemin.read_text("utf-8")
    assert "rendement garanti" not in contenu and "tradenova-exemple.io" not in contenu
    # Seconde analyse : réponse lue dans le cache, aucun appel, étape marquée interne.
    traceur = Traceur()
    flux_fixe.analyser(TEXTE, extracteur, SOURCES, traceur, "d1")
    assert modele.appels == 1
    assert traceur.etapes[1].genre == "INTERNAL"
    assert traceur.etapes[1].attributs["ioc.extraction.depuis_cache"] is True


def test_une_etape_en_erreur_est_marquee() -> None:
    traceur = Traceur()
    with pytest.raises(ValueError), traceur.etape("etape"):
        raise ValueError
    assert traceur.etapes[0].statut == "ERROR"
    assert traceur.etapes[0].attributs["error.type"] == "ValueError"


def test_commande_hors_ligne_par_defaut(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    donnees = tmp_path / "data"
    extracteur, _ = _extracteur(donnees / "llm")
    extracteur.extraire(TEXTE.split("\n", 1)[1])  # seul le premier document est en cache
    documents = tmp_path / "jeu.jsonl"
    lignes = [{"id": "d1", "texte": TEXTE}, {"id": "d2", "texte": TEXTE + "Autre version.\n"}]
    documents.write_text("\n".join(json.dumps(x) for x in lignes) + "\n", "utf-8")
    code = flux_fixe.main(
        [
            "--documents",
            str(documents),
            "--modele",
            "faux-modele",
            "--donnees",
            str(donnees),
            "--registre",
            str(RACINE / "evaluation" / "registre_fictif.toml"),
        ]
    )
    assert code == 2  # le second document n'est pas en cache : arrêt sans appel
    assert "1 documents analysés sur 2, 0 appels au modèle, 1 fiches à examiner" in (
        capsys.readouterr().out
    )
    fiches = (donnees / "mesures" / "fiches-jeu-faux-modele-consignes3-fictives.jsonl").read_text(
        "utf-8"
    )
    assert json.loads(fiches.splitlines()[0])["signaux"] == sorted(
        [Signal.LISTE_NOIRE, Signal.DOMAINE_RECENT]
    )
    assert (donnees / "traces" / "flux-jeu-faux-modele-consignes3-fictives.jsonl").exists()


def _entree(nom: str, date: str, genre: str = "domaine", origine: str = "site") -> Entree:
    return Entree(genre, nom, None, False, None, origine, "Usurpation", date)


def test_liste_noire_ne_voit_pas_les_inscriptions_posterieures() -> None:
    entrees = [
        _entree("ancien-exemple.com", "2025-03-01", origine="courriel"),
        _entree("ancien-exemple.com", "2025-01-15"),
        _entree("futur-exemple.com", "2026-02-01"),
        _entree("t.me", "2025-01-01", genre="plateforme"),
    ]
    assert liste_noire(entrees, dt.date(2025, 12, 31)) == {
        "ancien-exemple.com": dt.date(2025, 1, 15)
    }


def test_anciennete_rdap_d_abord_puis_premier_certificat() -> None:
    lignes = [
        {"domaine": "a.com", "rdap": {"creation": "2025-05-01"}, "crt": {"premier": "2025-06-01"}},
        {"domaine": "b.com", "rdap": {"creation": None}, "crt": {"premier": "2025-07-01"}},
        {"domaine": "c.com", "rdap": {"creation": "2026-03-01"}, "crt": {"premier": None}},
    ]
    creation, certificat = anciennetes(lignes, dt.date(2025, 12, 31))
    assert creation == {"a.com": dt.date(2025, 5, 1)}
    assert certificat == {"b.com": dt.date(2025, 7, 1)}


def test_charger_les_sources_de_la_collecte(tmp_path: Path) -> None:
    instantane = tmp_path / "2026-12-02.json"
    lecture = Lecture(entrees=[_entree("clone-exemple.com", "2025-09-01")])
    instantane.write_text(
        instantane_json(lecture, {"date_collecte": "2026-12-02"}), encoding="utf-8"
    )
    releves = tmp_path / "releves.jsonl"
    releves.write_text(
        json.dumps(
            {
                "domaine": "clone-exemple.com",
                "rdap": {"creation": None},
                "crt": {"premier": "2025-08-20"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    sources = charger(dt.date(2025, 12, 1), instantane, [releves])
    assert sources.liste_noire == {"clone-exemple.com": dt.date(2025, 9, 1)}
    assert "relevée le 02/12/2026" in sources.source_liste_noire
    assert sources.autorises  # référentiel versionné des domaines officiels
    constats = verifier_domaine("clone-exemple.com", sources)
    textes = " ".join(c.texte for c in constats)
    assert "n'a pas de date de création publiée" in textes
    assert "premier certificat connu date du 20/08/2025, 103 jours avant l'analyse" in textes
    assert {c.signal for c in constats} >= {Signal.LISTE_NOIRE, Signal.DOMAINE_RECENT}
