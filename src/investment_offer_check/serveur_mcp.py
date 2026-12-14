"""Serveur MCP local : les vérifications du projet, à la disposition d'un assistant.

MCP (Model Context Protocol) est un protocole standard qui donne des outils à un modèle. Ce serveur
en propose trois, ceux de l'agent (agent_outils.py), avec le même code et les mêmes réponses :
vérifier un domaine, chercher un nom, retrouver le titulaire d'un numéro d'agrément. Il n'appelle
aucun modèle, ne joint pas le réseau, ne visite aucun lien et n'écrit aucun fichier.

python -m investment_offer_check.serveur_mcp
    [--sources fictives | --sources collecte --instantane F --date-analyse J ...]

L'assistant lance cette commande lui-même et dialogue par l'entrée et la sortie standard : aucun
port n'est ouvert. La sortie standard est réservée aux messages du protocole ; le journal va sur la
sortie d'erreur et ne contient ni les valeurs demandées, ni les réponses.

La norme (version du 28 juillet 2026) demande à un serveur de valider les paramètres, de limiter le
débit et de nettoyer ce qu'il renvoie. Les réponses répètent la valeur demandée : elle est donc
ramenée à une seule ligne, sans caractère invisible, pour qu'un texte piégé ne puisse pas y écrire
un faux constat.

Avec --sources collecte, les constats viennent des listes réelles et partent chez l'assistant, donc
peut-être chez son fournisseur : à réserver à un usage local.
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from threading import Lock
from typing import Annotated, Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from investment_offer_check.agent_outils import (
    CHERCHER_NOM,
    DECLARATIONS,
    LONGUEUR_MAX,
    VERIFIER_AGREMENT,
    VERIFIER_DOMAINE,
    Outils,
)
from investment_offer_check.flux_fixe import ajouter_options_sources, charger_sources

NOM = "investment-offer-check"
APPELS_PAR_MINUTE = 60
INSTRUCTIONS = (
    "Vérifications en lecture seule sur une entité qui propose un placement : liste noire de "
    "l'AMF, registres des acteurs autorisés, ressemblance avec leurs domaines officiels, âge du "
    "domaine. Chaque constat porte sa source. L'absence de constat ne veut pas dire que l'entité "
    "est fiable, et un nom d'acteur autorisé est souvent usurpé. La décision revient à l'analyste."
)
INSTRUCTIONS_FICTIVES = " Les listes chargées sont fictives : aucun constat ne vise un acteur réel."
LECTURE_SEULE = ToolAnnotations(read_only_hint=True, open_world_hint=False)

journal = logging.getLogger("investment_offer_check.serveur_mcp")


def nettoyer(valeur: str) -> str:
    """Une seule ligne, sans caractère de contrôle ni caractère invisible."""
    une_ligne = " ".join(valeur.split())
    return "".join(c for c in une_ligne if unicodedata.category(c) not in {"Cc", "Cf"}).strip()


class Debit:
    """Au plus « maximum » appels sur toute période d'une minute."""

    def __init__(
        self, maximum: int = APPELS_PAR_MINUTE, horloge: Callable[[], float] = time.monotonic
    ) -> None:
        self.maximum = maximum
        self.horloge = horloge
        self._instants: deque[float] = deque()

    def autoriser(self) -> bool:
        maintenant = self.horloge()
        while self._instants and maintenant - self._instants[0] >= 60:
            self._instants.popleft()
        if len(self._instants) >= self.maximum:
            return False
        self._instants.append(maintenant)
        return True


class Verificateur:
    """Exécute un outil après nettoyage du paramètre, sous le plafond de débit.

    La bibliothèque lance chaque outil dans un fil d'exécution : le verrou évite que deux appels
    simultanés faussent le compte ou construisent deux fois l'index des noms.
    """

    def __init__(self, outils: Outils, debit: Debit) -> None:
        self.outils = outils
        self.debit = debit
        self._verrou = Lock()

    def executer(self, nom: str, cle: str, valeur: str) -> str:
        debut = time.perf_counter()
        with self._verrou:
            if not self.debit.autoriser():
                journal.warning("%s : refusé, plafond de débit atteint", nom)
                raise ToolError(
                    f"trop d'appels : au plus {self.debit.maximum} par minute, réessayer plus tard"
                )
            resultat = self.outils.executer(nom, {cle: nettoyer(valeur)})
        duree_ms = (time.perf_counter() - debut) * 1000
        journal.info("%s : %s, %.1f ms", nom, "refusé" if resultat.refuse else "fait", duree_ms)
        if resultat.refuse:
            raise ToolError(resultat.texte)
        return resultat.texte


def _parametre(outil: str, cle: str) -> Any:
    """Description et longueur maximale annoncées au client ; la longueur est contrôlée par
    Outils.executer, qui répond par un message lisible."""
    declaration = next(d for d in DECLARATIONS if d["name"] == outil)
    return Field(
        description=declaration["parameters"]["properties"][cle]["description"],
        json_schema_extra={"maxLength": LONGUEUR_MAX[cle]},
    )


def construire(outils: Outils, debit: Debit | None = None, fictif: bool = True) -> MCPServer:
    verificateur = Verificateur(outils, debit or Debit())
    serveur = MCPServer(
        NOM,
        instructions=INSTRUCTIONS + (INSTRUCTIONS_FICTIVES if fictif else ""),
        log_level="WARNING",
    )
    descriptions = {d["name"]: d["description"] for d in DECLARATIONS}

    def declarer(nom: str, titre: str) -> Callable[[Callable[..., str]], Callable[..., str]]:
        return serveur.tool(
            name=nom,
            title=titre,
            description=descriptions[nom],
            annotations=LECTURE_SEULE,
            structured_output=False,
        )

    @declarer(VERIFIER_DOMAINE, "Vérifier un domaine")
    def domaine(domaine: Annotated[str, _parametre(VERIFIER_DOMAINE, "domaine")]) -> str:
        return verificateur.executer(VERIFIER_DOMAINE, "domaine", domaine)

    @declarer(CHERCHER_NOM, "Chercher un nom")
    def nom(nom: Annotated[str, _parametre(CHERCHER_NOM, "nom")]) -> str:
        return verificateur.executer(CHERCHER_NOM, "nom", nom)

    @declarer(VERIFIER_AGREMENT, "Vérifier un numéro d'agrément")
    def numero(numero: Annotated[str, _parametre(VERIFIER_AGREMENT, "numero")]) -> str:
        return verificateur.executer(VERIFIER_AGREMENT, "numero", numero)

    return serveur


def main(arguments: list[str] | None = None) -> int:
    analyse = argparse.ArgumentParser(prog="python -m investment_offer_check.serveur_mcp")
    ajouter_options_sources(analyse)
    args = analyse.parse_args(arguments)
    sources = charger_sources(args)
    if isinstance(sys.stderr, io.TextIOWrapper):  # la norme demande UTF-8, Windows écrit en cp1252
        sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(asctime)s %(message)s")
    journal.setLevel(logging.INFO)
    journal.info("serveur prêt, sources « %s »", args.sources)
    construire(Outils(sources), fictif=args.sources == "fictives").run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
