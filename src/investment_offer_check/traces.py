"""Traces locales d'une analyse : une ligne JSON par étape, aucun service extérieur.

Les noms d'étapes et d'attributs suivent les conventions d'OpenTelemetry pour l'IA générative
(statut « Development », dépôt open-telemetry/semantic-conventions-genai, lu le 3 décembre
2026) : étape d'appel au modèle nommée « {gen_ai.operation.name} {gen_ai.request.model} », de
genre CLIENT, attributs gen_ai.provider.name, gen_ai.request.model, gen_ai.usage.input_tokens,
gen_ai.usage.output_tokens (qui inclut la réflexion) et gen_ai.usage.reasoning.output_tokens.
Les attributs propres au projet commencent par « ioc. ». Le format du fichier est un JSON simple,
pas l'export OTLP : un collecteur pourrait le relire, aucun n'est branché.

Une trace ne contient jamais le texte du document ni la réponse du modèle.
"""

from __future__ import annotations

import json
import secrets
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

Valeur = str | int | float | bool


@dataclass
class Etape:
    nom: str
    genre: str  # INTERNAL ou CLIENT
    trace_id: str
    span_id: str
    parent_span_id: str | None
    debut_ns: int
    fin_ns: int = 0
    statut: str = "OK"
    attributs: dict[str, Valeur] = field(default_factory=dict)


class Traceur:
    def __init__(
        self,
        horloge_ns: Callable[[], int] = time.time_ns,
        identifiant: Callable[[int], str] = secrets.token_hex,
    ) -> None:
        self.horloge_ns = horloge_ns
        self.identifiant = identifiant
        self.etapes: list[Etape] = []
        self._pile: list[Etape] = []
        self._trace_id = identifiant(16)

    def nouvelle_trace(self) -> None:
        self._trace_id = self.identifiant(16)

    @contextmanager
    def etape(self, nom: str, genre: str = "INTERNAL", **attributs: Valeur) -> Iterator[Etape]:
        etape = Etape(
            nom=nom,
            genre=genre,
            trace_id=self._trace_id,
            span_id=self.identifiant(8),
            parent_span_id=self._pile[-1].span_id if self._pile else None,
            debut_ns=self.horloge_ns(),
            attributs=dict(attributs),
        )
        self._pile.append(etape)
        try:
            yield etape
        except Exception as erreur:
            etape.statut = "ERROR"
            etape.attributs["error.type"] = type(erreur).__name__
            raise
        finally:
            etape.fin_ns = self.horloge_ns()
            self._pile.pop()
            self.etapes.append(etape)

    def ecrire(self, chemin: Path) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with chemin.open("w", encoding="utf-8", newline="\n") as f:
            for etape in self.etapes:
                f.write(json.dumps(asdict(etape), ensure_ascii=False) + "\n")
