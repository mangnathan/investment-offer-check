"""Client Gemini, par la bibliothèque officielle de Google (groupe d'installation « llm »).

C'est le seul module qui joint un autre hôte que ceux de la liste fermée de reseau.py : l'API du
modèle, par la bibliothèque de Google. Il n'est jamais installé ni appelé en CI ni dans les tests.
La clé est lue dans l'environnement ou dans le fichier .env local ; elle n'est jamais affichée,
écrite dans une trace ou dans un message d'erreur.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from investment_offer_check.extraction_llm import ModeleIndisponibleError, Sortie

DELAI_MS = 60_000
NIVEAU_REFLEXION = "MINIMAL"


class RefusDeQuotaModeleError(RuntimeError):
    """L'API a refusé pour quota (429) : arrêt définitif, aucune nouvelle tentative."""


def lire_cle(dossier: Path = Path(".")) -> str:
    """Clé de l'API : variable d'environnement GEMINI_API_KEY, sinon ligne du fichier .env."""
    cle = os.environ.get("GEMINI_API_KEY", "").strip()
    fichier = dossier / ".env"
    if not cle and fichier.exists():
        for ligne in fichier.read_text("utf-8").splitlines():
            nom, _, valeur = ligne.partition("=")
            if nom.strip() == "GEMINI_API_KEY":
                cle = valeur.strip().strip('"').strip("'")
    if not cle:
        raise RuntimeError("clé GEMINI_API_KEY absente de l'environnement et du fichier .env")
    return cle


class ModeleGemini:  # pragma: no cover - appelle l'API Gemini
    """Appel réel : température 0, sortie JSON contrainte par le schéma.

    La bibliothèque ne fait aucune nouvelle tentative d'elle-même : ses essais échapperaient au
    plafond. Les nouveaux essais après une indisponibilité sont faits par l'extracteur, qui tient
    le plafond par jour et l'intervalle entre deux appels avant chaque essai.
    """

    def __init__(self, nom: str, cle: str) -> None:
        from google import genai
        from google.genai import types

        self.nom = nom
        self._types = types
        self._client = genai.Client(
            api_key=cle,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
                timeout=DELAI_MS,
            ),
        )

    def generer(self, consignes: str, document: str, schema: dict[str, Any]) -> Sortie:
        import httpx
        from google.genai import errors

        config = self._types.GenerateContentConfig(
            system_instruction=consignes,
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=self._types.ThinkingConfig(
                thinking_level=self._types.ThinkingLevel(NIVEAU_REFLEXION)
            ),
        )
        try:
            reponse = self._client.models.generate_content(
                model=self.nom, contents=document, config=config
            )
        except errors.APIError as erreur:
            if erreur.code == 429 or erreur.status == "RESOURCE_EXHAUSTED":
                raise RefusDeQuotaModeleError(f"refus de quota : {erreur.status}") from None
            if erreur.code is not None and erreur.code >= 500:
                raise ModeleIndisponibleError(f"service indisponible : {erreur.code}") from None
            raise RuntimeError(f"erreur de l'API : {erreur.code} {erreur.status}") from None
        except httpx.TimeoutException:
            raise ModeleIndisponibleError(f"pas de réponse en {DELAI_MS // 1000} s") from None
        usage = reponse.usage_metadata
        return Sortie(
            texte=reponse.text or "",
            jetons_entree=(usage.prompt_token_count or 0) if usage else 0,
            jetons_sortie=(usage.candidates_token_count or 0) if usage else 0,
            jetons_reflexion=(usage.thoughts_token_count or 0) if usage else 0,
        )
