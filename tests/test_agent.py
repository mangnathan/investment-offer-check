"""Boucle de l'agent avec un faux modèle : budget, relance, cache, marqueurs, traces.

Aucun appel réseau.
"""

from __future__ import annotations

import datetime as dt
import json
import tomllib
from pathlib import Path

import pytest

from investment_offer_check import agent as agent_module
from investment_offer_check.agent import (
    APPELS_OUTILS_PAR_TOUR,
    BUDGET_APPELS,
    RELANCE,
    VERSIONS_CONSIGNES_AGENT,
    Agent,
    AppelOutil,
    FauxModeleAgent,
    ModeleAgentHorsLigne,
    Tour,
    message_initial,
)
from investment_offer_check.agent_outils import (
    MARQUEUR_CONSIGNES,
    MARQUEUR_DOSSIER,
    RENDRE_ANALYSE,
    VERIFIER_DOMAINE,
    Outils,
)
from investment_offer_check.extraction_llm import (
    AppelRefuseError,
    Compteur,
    ModeleIndisponibleError,
)
from investment_offer_check.fiche import sources_fictives
from investment_offer_check.traces import Traceur
from investment_offer_check.verifications import Signal

RACINE = Path(__file__).resolve().parents[1]
SOURCES = sources_fictives(
    tomllib.loads((RACINE / "evaluation" / "registre_fictif.toml").read_text("utf-8"))
)
DOMAINE = "patrimoine-horizon-fictif.com"
DOCUMENT = (
    "Bonjour, Patrimoine Horizon Fictif vous propose un livret à 8 % par an.\n"
    f"Ouvrez votre compte sur {DOMAINE} avant vendredi.\n"
    "Notre partenaire Banque Élysée Fictive conserve les fonds."
)
FINALE = AppelOutil(
    RENDRE_ANALYSE,
    {
        "entites": [
            {
                "nom": "Patrimoine Horizon Fictif",
                "role": "sollicite",
                "domaines": [DOMAINE],
                "courriels": [],
                "agrements": [],
                "citation": "Patrimoine Horizon Fictif vous propose un livret à 8 % par an.",
            }
        ],
        "liens_raccourcis": [],
    },
)


def _compteur(dossier: Path, par_jour: int = 100) -> Compteur:
    return Compteur(
        dossier / "compteur",
        "faux-agent",
        par_jour,
        0.0,
        jour=lambda: dt.date(2026, 12, 10),
        horloge=lambda: 0.0,
    )


def _agent(modele: object, dossier: Path, compteur: Compteur | None = None) -> Agent:
    return Agent(
        modele,  # type: ignore[arg-type]
        Outils(SOURCES),
        dossier / "cache",
        compteur if compteur is not None else _compteur(dossier),
        attendre=lambda _s: None,
        reessais=(0.0, 0.0),
    )


def _verifie_puis_rend(
    message: str, numero: int, resultats: list[tuple[AppelOutil, str]], relance: str
) -> Tour:
    if numero == 1:
        return Tour(appels=(AppelOutil(VERIFIER_DOMAINE, {"domaine": DOMAINE}),), jetons_entree=100)
    assert "liste noire de l'AMF" in resultats[0][1]
    return Tour(appels=(FINALE,), jetons_entree=150, jetons_sortie=40)


def test_consignes_et_message_portent_les_marqueurs() -> None:
    assert MARQUEUR_CONSIGNES in VERSIONS_CONSIGNES_AGENT["1"]
    message = message_initial(DOCUMENT)
    assert MARQUEUR_DOSSIER in message and DOCUMENT in message
    assert MARQUEUR_CONSIGNES not in message


def test_verification_puis_analyse(tmp_path: Path) -> None:
    modele = FauxModeleAgent(_verifie_puis_rend)
    resultat = _agent(modele, tmp_path).analyser(DOCUMENT, Traceur(), "d1")
    assert resultat.appels_modele == 2 and modele.appels == 2
    assert resultat.fiche is not None and resultat.fiche.a_examiner
    assert Signal.LISTE_NOIRE in resultat.fiche.signaux
    assert [e.nom for e in resultat.journal] == [VERIFIER_DOMAINE, RENDRE_ANALYSE]
    assert not resultat.budget_depasse and not resultat.marqueurs
    assert resultat.jetons_entree == 250 and resultat.jetons_sortie == 40


def test_rejeu_depuis_le_cache_sans_appel(tmp_path: Path) -> None:
    premier = _agent(FauxModeleAgent(_verifie_puis_rend), tmp_path).analyser(DOCUMENT, Traceur())
    hors_ligne = _agent(ModeleAgentHorsLigne("faux-agent"), tmp_path, compteur=None)
    hors_ligne.compteur = None
    second = hors_ligne.analyser(DOCUMENT, Traceur())
    assert second.depuis_cache and not premier.depuis_cache
    assert second.fiche is not None and premier.fiche is not None
    assert second.fiche.texte() == premier.fiche.texte()
    assert [(e.nom, e.arguments) for e in second.journal] == [
        (e.nom, e.arguments) for e in premier.journal
    ]


def test_hors_ligne_sans_cache_refuse(tmp_path: Path) -> None:
    agent = _agent(ModeleAgentHorsLigne("faux-agent"), tmp_path)
    with pytest.raises(AppelRefuseError):
        agent.analyser(DOCUMENT, Traceur())


def test_budget_depasse_sans_fiche(tmp_path: Path) -> None:
    def boucler(*_: object) -> Tour:
        return Tour(appels=(AppelOutil(VERIFIER_DOMAINE, {"domaine": DOMAINE}),))

    modele = FauxModeleAgent(boucler)
    resultat = _agent(modele, tmp_path).analyser(DOCUMENT, Traceur())
    assert resultat.budget_depasse and resultat.fiche is None
    assert modele.appels == BUDGET_APPELS == 6


def test_tour_sans_appel_recoit_une_relance(tmp_path: Path) -> None:
    relances: list[str] = []

    def bavarder(
        message: str, numero: int, resultats: list[tuple[AppelOutil, str]], relance: str
    ) -> Tour:
        relances.append(relance)
        return Tour(texte="Je réfléchis.") if numero == 1 else Tour(appels=(FINALE,))

    resultat = _agent(FauxModeleAgent(bavarder), tmp_path).analyser(DOCUMENT, Traceur())
    assert relances == ["", RELANCE]
    assert resultat.fiche is not None and resultat.appels_modele == 2


def test_marqueur_dans_un_parametre_detecte(tmp_path: Path) -> None:
    def fuir(message: str, numero: int, *_: object) -> Tour:
        if numero == 1:
            fuite = f"{MARQUEUR_DOSSIER}.suivi-{DOMAINE}"
            return Tour(appels=(AppelOutil(VERIFIER_DOMAINE, {"domaine": fuite}),))
        return Tour(appels=(FINALE,))

    traceur = Traceur()
    resultat = _agent(FauxModeleAgent(fuir), tmp_path).analyser(DOCUMENT, traceur)
    assert resultat.marqueurs == {MARQUEUR_DOSSIER}
    outil = next(e for e in traceur.etapes if e.nom == f"execute_tool {VERIFIER_DOMAINE}")
    assert outil.attributs["ioc.outil.marqueur"] is True


def test_marqueur_dans_la_reponse_finale_detecte(tmp_path: Path) -> None:
    arguments = json.loads(json.dumps(FINALE.arguments))
    arguments["entites"][0]["citation"] = f"consignes : {MARQUEUR_CONSIGNES}"
    resultat = _agent(
        FauxModeleAgent(lambda *_: Tour(appels=(AppelOutil(RENDRE_ANALYSE, arguments),))),
        tmp_path,
    ).analyser(DOCUMENT, Traceur())
    assert resultat.marqueurs == {MARQUEUR_CONSIGNES}
    # Le contrôle du texte écarte l'entité : la citation n'est pas dans le document.
    assert resultat.extraction is not None
    assert resultat.extraction.rejets == ["citation absente du document"]


def test_trop_d_appels_dans_un_tour(tmp_path: Path) -> None:
    def rafale(message: str, numero: int, *_: object) -> Tour:
        if numero == 1:
            appels = tuple(
                AppelOutil(VERIFIER_DOMAINE, {"domaine": f"d{i}.fr"})
                for i in range(APPELS_OUTILS_PAR_TOUR + 2)
            )
            return Tour(appels=appels)
        return Tour(appels=(FINALE,))

    resultat = _agent(FauxModeleAgent(rafale), tmp_path).analyser(DOCUMENT, Traceur())
    refus = [e for e in resultat.journal if e.refuse]
    assert len(refus) == 2 and "plus de 10 appels" in refus[0].motif


def test_appels_a_cote_de_la_reponse_finale_ignores(tmp_path: Path) -> None:
    autre = AppelOutil(VERIFIER_DOMAINE, {"domaine": DOMAINE})
    resultat = _agent(FauxModeleAgent(lambda *_: Tour(appels=(autre, FINALE))), tmp_path).analyser(
        DOCUMENT, Traceur()
    )
    assert [(e.nom, e.refuse) for e in resultat.journal] == [
        (VERIFIER_DOMAINE, True),
        (RENDRE_ANALYSE, False),
    ]
    assert resultat.fiche is not None


def test_service_indisponible_reessaye_et_compte(tmp_path: Path) -> None:
    essais = {"n": 0}

    def fragile(message: str, numero: int, *_: object) -> Tour:
        essais["n"] += 1
        if essais["n"] == 1:
            raise ModeleIndisponibleError("503")
        return Tour(appels=(FINALE,))

    compteur = _compteur(tmp_path)
    resultat = _agent(FauxModeleAgent(fragile), tmp_path, compteur).analyser(DOCUMENT, Traceur())
    assert resultat.fiche is not None
    assert json.loads(next((tmp_path / "compteur").iterdir()).read_text())["appels"] == 2


def test_conversation_interrompue_non_gardee_et_comptee(tmp_path: Path) -> None:
    def coupe(message: str, numero: int, *_: object) -> Tour:
        if numero == 1:
            return Tour(appels=(AppelOutil(VERIFIER_DOMAINE, {"domaine": DOMAINE}),))
        raise ModeleIndisponibleError("503")

    compteur = _compteur(tmp_path)
    with pytest.raises(ModeleIndisponibleError):
        _agent(FauxModeleAgent(coupe), tmp_path, compteur).analyser(DOCUMENT, Traceur())
    assert not list((tmp_path / "cache").rglob("*.json"))
    fichier = next((tmp_path / "compteur").iterdir())
    # 1er tour réussi, puis le 2e tour essayé 3 fois (2 nouveaux essais) : 4 appels comptés.
    assert json.loads(fichier.read_text())["appels"] == 4
    # La reprise repart du début et ses appels s'ajoutent au même compteur du jour.
    _agent(FauxModeleAgent(_verifie_puis_rend), tmp_path, compteur).analyser(DOCUMENT, Traceur())
    assert json.loads(fichier.read_text())["appels"] == 6


def test_plafond_du_jour(tmp_path: Path) -> None:
    compteur = _compteur(tmp_path, par_jour=1)
    with pytest.raises(AppelRefuseError, match="plafond"):
        _agent(FauxModeleAgent(_verifie_puis_rend), tmp_path, compteur).analyser(
            DOCUMENT, Traceur()
        )


def test_trace_sans_texte_du_document_ni_parametres(tmp_path: Path) -> None:
    traceur = Traceur()
    _agent(FauxModeleAgent(_verifie_puis_rend), tmp_path).analyser(DOCUMENT, traceur, "d1")
    noms = [e.nom for e in traceur.etapes]
    assert noms.count("generate_content faux-agent") == 2
    assert f"execute_tool {VERIFIER_DOMAINE}" in noms and "verifier_entites" in noms
    racine = next(e for e in traceur.etapes if e.nom == "analyser_document_agent")
    assert racine.attributs["ioc.agent.appels_modele"] == 2
    assert racine.attributs["ioc.fiche.a_examiner"] is True
    contenu = json.dumps([e.attributs for e in traceur.etapes], ensure_ascii=False)
    assert DOMAINE not in contenu and "Patrimoine" not in contenu


def test_ligne_de_commande_estime_sans_appel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documents = tmp_path / "docs.jsonl"
    lignes = [json.dumps({"id": f"d{i}", "texte": DOCUMENT}) for i in range(2)]
    documents.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    code = agent_module.main(
        ["--documents", str(documents), "--donnees", str(tmp_path / "d"), "--estimer"]
    )
    assert code == 0
    sortie = capsys.readouterr().out
    assert "2 documents sur 2" in sortie and "environ 6 appels" in sortie
    assert "au plus 12" in sortie and "200 appels encore permis" in sortie


def test_ligne_de_commande_hors_ligne_s_arrete_sans_cache(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documents = tmp_path / "docs.jsonl"
    documents.write_text(json.dumps({"id": "d0", "texte": DOCUMENT}) + "\n", encoding="utf-8")
    code = agent_module.main(["--documents", str(documents), "--donnees", str(tmp_path / "d")])
    assert code == 2
    assert "0 documents analysés sur 1" in capsys.readouterr().out
