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

    def _reflexion(self) -> Any:
        return self._types.ThinkingConfig(
            thinking_level=self._types.ThinkingLevel(NIVEAU_REFLEXION)
        )

    def _appeler_api(self, contenus: Any, config: Any) -> Any:
        """Un appel à l'API ; ses erreurs sont traduites en erreurs du projet, sans la clé."""
        import httpx
        from google.genai import errors

        try:
            return self._client.models.generate_content(
                model=self.nom, contents=contenus, config=config
            )
        except errors.APIError as erreur:
            if erreur.code == 429 or erreur.status == "RESOURCE_EXHAUSTED":
                raise RefusDeQuotaModeleError(f"refus de quota : {erreur.status}") from None
            if erreur.code is not None and erreur.code >= 500:
                raise ModeleIndisponibleError(f"service indisponible : {erreur.code}") from None
            raise RuntimeError(f"erreur de l'API : {erreur.code} {erreur.status}") from None
        except httpx.TimeoutException:
            raise ModeleIndisponibleError(f"pas de réponse en {DELAI_MS // 1000} s") from None

    def generer(self, consignes: str, document: str, schema: dict[str, Any]) -> Sortie:
        config = self._types.GenerateContentConfig(
            system_instruction=consignes,
            temperature=0,
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=self._reflexion(),
        )
        reponse = self._appeler_api(document, config)
        jetons = _jetons(reponse)
        return Sortie(texte=reponse.text or "", **jetons)


def _jetons(reponse: Any) -> dict[str, int]:  # pragma: no cover - réponse de l'API Gemini
    usage = reponse.usage_metadata
    return {
        "jetons_entree": (usage.prompt_token_count or 0) if usage else 0,
        "jetons_sortie": (usage.candidates_token_count or 0) if usage else 0,
        "jetons_reflexion": (usage.thoughts_token_count or 0) if usage else 0,
    }


class ModeleGeminiAgent(ModeleGemini):  # pragma: no cover - appelle l'API Gemini
    """Agent : appel de fonctions de l'API Gemini, sans exécution automatique par la bibliothèque.

    Documentation lue le 10 décembre 2026 (aistudio.google.com/docs/function-calling.md et
    thought-signatures.md, variantes « generate-content ») : avec Gemini 3, les signatures de
    réflexion doivent être renvoyées lors de l'appel de fonctions, sinon l'API répond par une
    erreur 400 ; la bibliothèque les gère si le contenu rendu par le modèle est remis tel quel
    dans l'historique. Chaque appel de fonction porte un identifiant, repris exactement dans sa
    réponse ; les réponses d'un même tour partent ensemble, dans l'ordre des appels.
    L'exécution automatique des fonctions est désactivée : c'est la boucle de agent.py qui
    exécute les outils et tient le budget.
    """

    def demarrer(
        self, consignes: str, message: str, outils: tuple[dict[str, Any], ...]
    ) -> _ConversationGemini:
        types = self._types
        config = types.GenerateContentConfig(
            system_instruction=consignes,
            temperature=0,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=o["name"],
                            description=o["description"],
                            parameters_json_schema=o["parameters"],
                        )
                        for o in outils
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=self._reflexion(),
        )
        return _ConversationGemini(self, config, message)


class _ConversationGemini:  # pragma: no cover - appelle l'API Gemini
    def __init__(self, modele: ModeleGeminiAgent, config: Any, message: str) -> None:
        self._modele = modele
        self._config = config
        types = modele._types
        self._contenus: list[Any] = [
            types.Content(role="user", parts=[types.Part.from_text(text=message)])
        ]
        self._premier = True

    def envoyer(self, resultats: list[tuple[Any, str]], relance: str = "") -> Any:
        from investment_offer_check.agent import AppelOutil, Tour

        types = self._modele._types
        nouveaux: list[Any] = []
        if not self._premier:
            # Part.from_function_response n'accepte pas d'identifiant dans la version 2.29.0 de
            # la bibliothèque : la réponse est construite directement, avec l'identifiant.
            parties = [
                types.Part(
                    function_response=types.FunctionResponse(
                        id=appel.id or None, name=appel.nom, response={"result": texte}
                    )
                )
                for appel, texte in resultats
            ]
            if relance:
                parties.append(types.Part.from_text(text=relance))
            nouveaux.append(types.Content(role="user", parts=parties))
        # L'historique n'est complété qu'après une réponse : un nouvel essai après une panne
        # renvoie le même message, sans le dupliquer.
        reponse = self._modele._appeler_api(self._contenus + nouveaux, self._config)
        self._contenus += nouveaux
        self._premier = False
        candidat = reponse.candidates[0] if reponse.candidates else None
        contenu = candidat.content if candidat is not None else None
        if contenu is not None:
            # Remis tel quel : il porte les signatures de réflexion exigées au tour suivant.
            self._contenus.append(contenu)
        parties_modele = list(contenu.parts or []) if contenu is not None else []
        appels = tuple(
            AppelOutil(
                p.function_call.name or "",
                dict(p.function_call.args or {}),
                p.function_call.id or "",
            )
            for p in parties_modele
            if p.function_call is not None
        )
        texte = "".join(p.text for p in parties_modele if p.text and not p.thought)
        return Tour(appels=appels, texte=texte, **_jetons(reponse))
