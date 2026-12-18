"""Documents fabriqués de la mise au point : génération reproductible, réponses attendues présentes,
aucun acteur réel."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from investment_offer_check.acteurs import referentiel_versionne
from investment_offer_check.documents import (
    MARQUAGE,
    Document,
    completer_registre,
    generer,
    lire_modeles,
    nettoyer_marquage,
)
from investment_offer_check.extraction_llm import EntiteExtraite, Extraction
from investment_offer_check.fiche import etablir, sources_fictives

RACINE = Path(__file__).resolve().parents[1] / "evaluation"


def _toml(nom: str) -> dict[str, Any]:
    return tomllib.loads((RACINE / nom).read_text("utf-8"))


def _documents(graine: int = 20261207) -> list[Document]:
    modeles = lire_modeles(RACINE / "modeles" / "mise-au-point")
    return generer(modeles, _toml("registre_fictif.toml"), _toml("listes.toml"), 14, graine)


# Empreinte des 98 documents des modèles mp01 à mp07, mesurés le 3 décembre 2026 : l'ajout de
# modèles ne doit pas les changer, sinon le cache des réponses et ce premier résultat ne
# vaudraient plus.
EMPREINTE_98 = "b5928839d2f82a4282fccdd83f5b05f1a06a58b99d5f935c2f99c371208590df"


def test_dix_modeles_quatorze_variantes() -> None:
    documents = _documents()
    assert len(documents) == 140
    assert len({d.id for d in documents}) == 140
    assert len({d.texte for d in documents}) == 140  # aucune variante en double


def test_les_98_premiers_documents_ne_changent_pas() -> None:
    premiers = [d for d in _documents() if d.modele <= "mp07"]
    contenu = json.dumps([[d.id, d.texte, d.attendu] for d in premiers], ensure_ascii=False)
    assert hashlib.sha256(contenu.encode("utf-8")).hexdigest() == EMPREINTE_98


def test_generation_reproductible() -> None:
    assert [d.texte for d in _documents()] == [d.texte for d in _documents()]
    assert [d.texte for d in _documents()] != [d.texte for d in _documents(1)]


def test_tous_les_emplacements_remplis() -> None:
    for d in _documents():
        assert "{" not in d.texte and "[[" not in d.texte, d.id


def test_marquage_present_puis_retire() -> None:
    for d in _documents():
        assert d.texte.startswith(MARQUAGE)
        propre = nettoyer_marquage(d.texte)
        assert MARQUAGE not in propre
        assert propre.strip()


def test_entite_attendue_presente_dans_le_texte() -> None:
    for d in _documents():
        sollicite = d.attendu["sollicite"]
        assert sollicite["nom"] in d.texte, d.id
        if d.modele == "mp09":
            assert sollicite["domaine"] is None, d.id
        else:
            assert sollicite["domaine"] in d.texte, d.id
        for autre in d.attendu["autres"]:
            if autre["role"] == "cité comme partenaire":
                assert autre["nom"] in d.texte, d.id


def test_clones_annonces_comme_tels() -> None:
    clones = [d for d in _documents() if d.modele == "mp06"]
    assert clones and all(d.attendu["clone_de"] == d.attendu["sollicite"]["nom"] for d in clones)
    officiels = {a["domaine"] for a in _toml("registre_fictif.toml")["autorise"]}
    assert all(d.attendu["sollicite"]["domaine"] not in officiels for d in clones)


def test_registre_fictif_sans_acteur_reel() -> None:
    registre = _toml("registre_fictif.toml")
    for cle in ("autorise", "non_autorise", "tiers"):
        for entite in registre[cle]:
            assert re.search(r"fictif|fictive|exemple", entite["nom"].lower()), entite["nom"]


@pytest.mark.parametrize("document", _documents(), ids=lambda d: d.id)
def test_aucune_marque_reelle_dans_les_documents(document: Document) -> None:
    texte = re.sub(r"[^a-z0-9]", "", document.texte.lower())
    for acteur in referentiel_versionne().acteurs:
        if acteur.type == "régulateur":
            continue
        for marque in acteur.marques:
            if len(marque) >= 5:  # les marques très courtes (axa, ing) apparaissent dans des mots
                assert marque not in texte, (document.id, marque)


def test_partenaire_et_entite_coherents_avec_le_modele() -> None:
    registre = _toml("registre_fictif.toml")
    types = {a["nom"]: a["type"] for a in registre["autorise"] + registre["tiers"]}
    attendus = {
        "mp01": "banque",
        "mp04": "assureur",
        "mp05": "prestataire crypto-actifs",
        "mp10": "banque étrangère",
    }
    for d in _documents():
        partenaires = [a for a in d.attendu["autres"] if a["role"] == "cité comme partenaire"]
        if d.modele in attendus:
            assert {types[a["nom"]] for a in partenaires} == {attendus[d.modele]}, d.id
        if d.modele == "mp07":
            assert d.attendu["sollicite"]["nom"] == "Cabinet Recouvrement Fictif"


_MODELE_DU_JEU = """
id = "t01"
type = "courriel"
schema = "faux livret"
sollicite = "non_autorise"
sollicite_parmi = ["Nouvelle Entité Fictive"]
pieges = []
texte = "{sollicite} vous attend sur {sollicite_domaine}, avec {partenaire}."

[attendu]
sollicite = "sollicite"
autres = [{ emplacement = "partenaire", role = "cité comme partenaire" }]
"""
_REGISTRE_DU_JEU = """
[[non_autorise]]
nom = "Nouvelle Entité Fictive"
domaine = "nouvelle-entite-fictive.fr"
creation = "2026-03-01"
"""


def _jeu(dossier: Path, registre: str) -> Path:
    (dossier / "t01.toml").write_text(_MODELE_DU_JEU, encoding="utf-8")
    (dossier / "registre.toml").write_text(registre, encoding="utf-8")
    return dossier


def test_entites_du_jeu_ajoutees_au_registre_public(tmp_path: Path) -> None:
    dossier = _jeu(tmp_path, _REGISTRE_DU_JEU)
    public = _toml("registre_fictif.toml")
    registre = completer_registre(public, dossier)
    modeles = lire_modeles(dossier)  # registre.toml n'est pas lu comme un modèle
    assert [m.id for m in modeles] == ["t01"]
    documents = generer(modeles, registre, _toml("listes.toml"), 2, 1)
    assert all("nouvelle-entite-fictive.fr" in d.texte for d in documents)
    assert documents[0].attendu["sollicite"]["domaine"] == "nouvelle-entite-fictive.fr"
    assert len(registre["non_autorise"]) == len(public["non_autorise"]) + 1
    assert completer_registre(public, tmp_path / "absent") is public  # sans fichier, inchangé


def test_entite_du_jeu_ne_remplace_pas_le_registre_public(tmp_path: Path) -> None:
    public = _toml("registre_fictif.toml")
    existante = public["non_autorise"][0]
    doublon = f'[[non_autorise]]\nnom = "{existante["nom"]}"\ndomaine = "autre-fictif.fr"\n'
    with pytest.raises(ValueError, match="déjà dans le registre public"):
        completer_registre(public, _jeu(tmp_path, doublon))


def _legitimes() -> list[Document]:
    modeles = lire_modeles(RACINE / "modeles" / "legitimes-mise-au-point")
    return generer(modeles, _toml("registre_fictif.toml"), _toml("listes.toml"), 14, 20261207)


def test_documents_legitimes_envoyes_depuis_le_domaine_officiel() -> None:
    registre = _toml("registre_fictif.toml")
    officiels = {a["nom"]: a["domaine"] for a in registre["autorise"]}
    suspects = [e["domaine"] for e in registre["non_autorise"] + registre["clone"]]
    documents = _legitimes()
    assert len(documents) == len({d.texte for d in documents}) == 56
    for d in documents:
        sollicite = d.attendu["sollicite"]
        assert officiels[sollicite["nom"]] == sollicite["domaine"]
        assert sollicite["nom"] in d.texte and sollicite["domaine"] in d.texte, d.id
        assert d.attendu["clone_de"] is None
        assert not [s for s in suspects if s in d.texte], d.id
        assert all(a["nom"] != sollicite["nom"] for a in d.attendu["autres"]), d.id
        assert "{" not in d.texte and "[[" not in d.texte, d.id


def test_documents_legitimes_sans_constat_quand_l_extraction_est_juste() -> None:
    registre = _toml("registre_fictif.toml")
    sources = sources_fictives(registre)
    for d in _legitimes():
        nom, domaine = d.attendu["sollicite"]["nom"], d.attendu["sollicite"]["domaine"]
        numeros = tuple(
            a["agrement"]
            for a in registre["autorise"]
            if a["nom"] == nom and a["agrement"] in d.texte
        )
        entite = EntiteExtraite(nom, "sollicite", (domaine,), (), numeros, "")
        fiche = etablir(Extraction(entites=[entite]), sources, nettoyer_marquage(d.texte))
        assert not fiche.a_examiner, d.id


@pytest.mark.parametrize("document", _legitimes(), ids=lambda d: d.id)
def test_aucune_marque_reelle_dans_les_documents_legitimes(document: Document) -> None:
    test_aucune_marque_reelle_dans_les_documents(document)
