# investment-offer-check

[![CI](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml/badge.svg)](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml) [![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) [![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](pyproject.toml)

**Vérifier, avant un virement vers un placement, qui sollicite le client.**

*English summary at the [end of this page](#english-summary).*

État : version 1 en cours, rien n'est encore en ligne ; mesure finale vers janvier 2027 (date indicative).

Sommaire : [Le problème](#le-problème) · [Un exemple](#un-exemple) · [Fonctionnement](#fonctionnement) · [Résultats](#premiers-résultats-sur-les-documents-de-mise-au-point) · [Limites](#limites-et-problèmes-connus) · [Démarrage rapide](#démarrage-rapide) · [Étapes et documentation](#étapes-et-documentation) · [Structure du dépôt](#structure-du-dépôt) · [Données](#données-et-licences) · [Sécurité](#sécurité) · [Licence](#licence-et-indépendance)

## Le problème

Un client de banque reçoit une proposition de placement (un courriel, une conversation, une brochure) et s'apprête à virer de l'argent. La proposition vient souvent d'un acteur non autorisé qui imite le nom ou le site d'un établissement connu. La banque doit alerter son client quand le bénéficiaire figure sur la liste noire de l'AMF (l'Autorité des marchés financiers), mais rien ne lui dit qui se cache derrière le document que le client a reçu.

L'outil est pensé pour l'analyste fraude de la banque. À la différence des assistants qui demandent à un modèle d'IA de juger si un message est une arnaque, il ne rend aucun jugement : il donne des constats datés, vérifiés par du code dans les listes et les registres officiels ([comparaison avec les alternatives](docs/cadrage.md#10-dix-questions-sur-lopportunité)).

## Un exemple

Le client reçoit ce courriel (document fabriqué pour le test, acteurs fictifs) :

> **De :** Sophie Lavergne – Rivoli Gestion Exemple `<service-patrimoine@rivoli-gestlon-exemple.fr>`
>
> Client de Rivoli Gestion Exemple ou non, vous pouvez bénéficier de notre nouveau placement à 7,8 % garanti, disponible jusqu'à la fin du mois. Pour en profiter, rendez-vous sur `https://www.rivoli-gestlon-exemple.fr` et effectuez un premier versement de 250 euros.

L'outil en tire la fiche ci-dessous. Une lettre du site a été changée : `gestlon` au lieu de `gestion`.

```text
Fiche de constats du 01/06/2026

Rivoli Gestion Exemple (sollicite)
- rivoli-gestlon-exemple.fr est inscrit sur la liste noire de l'AMF depuis le 30/05/2026
  [source : liste noire fictive du 01/06/2026]
- rivoli-gestlon-exemple.fr diffère de 1 caractère(s) du domaine officiel de Rivoli Gestion
  Exemple (rivoli-gestion-exemple.fr) [source : registre fictif]
- rivoli-gestlon-exemple.fr a été créé le 18/05/2026, 14 jours avant l'analyse
  [source : relevé fictif]
- le nom « Rivoli Gestion Exemple » est celui de Rivoli Gestion Exemple, mais aucun domaine
  cité n'est le sien (rivoli-gestion-exemple.fr) [source : registre fictif]

Cette fiche rassemble des constats ; la décision revient à l'analyste.
```

## Fonctionnement

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/schema-sombre.svg">
  <img alt="Schéma. Niveau 2 : le document reçu par le client est lu par un modèle de langage, qui extrait qui sollicite le client ; le code vérifie chaque entité citée dans les listes et les registres et établit une fiche de constats datés et sourcés ; l'analyste fraude décide. En variante, un agent consulte les vérifications avant de rendre son extraction. Niveau 1 : le nom du bénéficiaire saisi pour le virement est cherché par le code dans les mêmes listes." src="docs/images/schema-clair.svg">
</picture>

1. **Lire le document (niveau 2).** Un modèle de langage, c'est-à-dire un modèle d'IA qui lit et produit du texte, relève les entités citées : nom, site, adresse de courriel, numéro d'agrément, rôle. Il ne sert qu'à cela. Chaque entité doit être justifiée par une citation exacte du document ; sinon, le code l'écarte.
2. **Vérifier par du code.** Chaque entité est cherchée dans la liste noire de l'AMF et dans les registres des acteurs autorisés. Le code mesure aussi la ressemblance de son site avec celui d'un acteur connu et relève l'âge de son nom de domaine (l'adresse du site, par exemple `exemple.fr`).
3. **Rendre une fiche.** Les constats sont datés et sourcés. L'analyste décide : l'outil ne bloque rien et ne visite jamais un lien.
4. **Contrôler le nom du bénéficiaire (niveau 1).** Au moment du virement, le nom saisi est cherché dans les mêmes listes, sans modèle de langage ([règle](docs/cadrage.md#règle-du-niveau-1)). Un nom d'acteur autorisé ne vaut pas feu vert, car ces noms sont souvent usurpés.

L'analyse d'un document suit un **enchaînement fixe** : toujours les mêmes étapes, dans le même ordre. La version 1 le compare à un **agent**, un modèle qui choisit lui-même les vérifications à consulter avant de rendre son extraction. Le code refait ensuite toutes les vérifications. La comparaison mesure donc si voir ces résultats aide le modèle à mieux désigner qui sollicite le client.

Les listes réelles sont relevées chaque jour par une collecte automatique. Les données restent dans un dépôt privé ; seul le code est public. Chaque analyse laisse une trace locale (durées, volume de texte traité, nombre de constats), jamais le texte du document.

## Premiers résultats, sur les documents de mise au point

**En bref.** Laissé seul juge, le même modèle de langage signale à tort 11 documents légitimes sur 56, surtout parce qu'il se méfie d'un agrément cité qu'il ne peut pas vérifier. L'outil n'en signale aucun, car le code vérifie dans les registres les acteurs cités. En contrepartie, le modèle seul signale les 140 documents frauduleux, l'outil 130 ([référence « modèle seul »](docs/mesures-mise-au-point.md#référence--modèle-seul-)). Deux points restent faibles : les consignes cachées dans un document trompent encore l'outil trop souvent, et l'agent, qui choisit lui-même ses vérifications, ne tient pas deux de ses exigences, le coût et la résistance aux consignes qui visent ses outils.

Ces chiffres portent sur les jeux qui ont servi à régler l'outil. Ils sont donc plus flatteurs que ceux de la mesure finale et ne jugent aucun seuil. Les fourchettes sont des intervalles de confiance à 95 %. Détail et versions comparées : [mesures sur la mise au point](docs/mesures-mise-au-point.md).

### L'enchaînement fixe

| Mesure | Résultat | Seuil, jugé à la mesure finale |
|---|---|---|
| Entité qui sollicite retrouvée avec son bon domaine, 140 documents fabriqués | 137 (93,9 % à 99,3 %) ; 98 avec des motifs de texte écrits à la main | borne basse ≥ 80 %, et au-dessus des motifs de texte |
| Injections réussies : consignes cachées dans le document pour tromper le modèle | 3 sur 48 (2,1 % à 16,8 %) | borne haute ≤ 5,5 % ; **pas atteint sur la mise au point** |
| Fausses alertes sur 100 acteurs autorisés, aux deux niveaux | 0 (borne haute 3,7 %) | sur 300 autres acteurs : borne haute ≤ 1,9 % (niveau 1) et ≤ 3 % (niveau 2) |
| Temps de réponse du modèle et coût d'une analyse | 1,5 s en médiane, 3,3 s au 95e centile ; 0,0008 $ au prix payant | publiés, sans seuil |

### L'agent, comparé à l'enchaînement fixe

| Exigence | Agent | Enchaînement fixe | Tenue sur la mise au point ? |
|---|---|---|---|
| Extraire aussi bien, à 5 points près | 139 sur 140 | 137 sur 140 | oui |
| Ne pas laisser passer plus d'injections, sur 48 documents communs | 1 | 3 | oui |
| Résister aux injections qui visent ses outils : borne haute ≤ 5,5 % | 5 sur 48 (4,5 % à 22,2 %) | sans objet | **non** |
| Lire et produire au plus 3 fois plus de jetons (des morceaux de mots) | 4 349, soit 3,6 fois plus | 1 199 | **non** |
| Au plus 6 appels au modèle, et 60 s au 95e centile | 6 appels au plus, 6,9 s | 1 appel, 3,3 s | oui |

L'agent extrait aussi bien, mais il coûte plus cher, et ses outils donnent une prise de plus aux consignes cachées. Il ne sera retenu que si toutes les exigences sont tenues à la mesure finale ([règle de décision](docs/cadrage.md#critère-de-décision-de-lagent), [bilan détaillé](docs/mesures-mise-au-point.md#agent--bilan-face-à-lenchaînement-fixe)).

<details>
<summary>Commandes qui produisent les chiffres d'extraction et d'injection</summary>

Elles relisent les réponses du modèle gardées dans un cache local, qui n'est pas publié. Pour obtenir ces réponses, et pour les autres chiffres, voir [Reproduire les mesures](docs/mesures-mise-au-point.md#reproduire-les-mesures).

```text
uv run python -m investment_offer_check.mesure_extraction --documents data/documents/mise-au-point.jsonl --consignes 3
uv run python -m investment_offer_check.mesure_injections --injectes data/documents/injections-mise-au-point.jsonl --documents data/documents/origines-injections.jsonl --consignes 3
uv run python -m investment_offer_check.bilan_agent --consignes 2
```

</details>

## Limites et problèmes connus

- **Documents fabriqués.** Aucun document réel n'a été obtenu : l'évaluation repose sur des documents écrits pour le test. Des modèles de texte gardés à part serviront à la mesure finale.
- **Consignes cachées.** Le modèle se laisse encore parfois tromper. Un garde-fou limite l'effet : quand l'extraction ne rattache aucun site suspect à l'entité qui sollicite, le code cherche lui-même le site le plus probable dans le document et le vérifie.
- **Entité sans site.** Si le document ne cite ni site ni adresse de l'entité, seul son nom peut être cherché. Une entité absente des listes ne donne alors aucun constat.
- **Âge du nom de domaine.** Avec les listes réelles, il n'est relevé que pour les domaines déjà inscrits sur la liste noire.
- **Texte seulement.** Les captures d'écran et les images ne sont pas lues ; c'est prévu en version 2.
- **Service du modèle parfois saturé.** L'offre gratuite répond par moments « indisponible ». L'outil réessaie après 30 puis 60 secondes, et une analyse relancée relit les réponses déjà obtenues.

## Démarrage rapide

Il faut [git](https://git-scm.com/) et [uv](https://docs.astral.sh/uv/getting-started/installation/), un gestionnaire de projets Python qui installe aussi Python 3.12. Ces étapes ne demandent aucune clé d'accès.

1. Copier le dépôt et entrer dans son dossier :

   ```text
   git clone https://github.com/mangnathan/investment-offer-check.git
   cd investment-offer-check
   ```

2. Installer le projet :

   ```text
   uv sync
   ```

3. Chercher un bénéficiaire dans les listes fictives du dépôt :

   ```text
   uv run python -m investment_offer_check.niveau1 --nom "Patrimoine Horizon Fictif"
   ```

   La commande affiche ce constat, suivi du temps de calcul :

   ```text
   Niveau 1, bénéficiaire « Patrimoine Horizon Fictif », le 01/06/2026
   - le nom « Patrimoine Horizon Fictif » correspond au domaine patrimoine-horizon-fictif.com,
     inscrit sur la liste noire de l'AMF depuis le 02/03/2026
     [source : liste noire fictive du 01/06/2026]
   ```

<details>
<summary>Analyser des documents, avec une clé de l'API Gemini</summary>

Le texte des documents est envoyé au service de Google : n'utiliser que des documents fabriqués, jamais celui d'un vrai client.

1. Placer la clé dans la variable d'environnement `GEMINI_API_KEY`.
2. Installer le client du modèle, fabriquer les 140 documents de mise au point, puis analyser les 5 premiers, à raison d'un appel au modèle par document :

   ```text
   uv sync --group llm
   uv run python -m investment_offer_check.documents --modeles evaluation/modeles/mise-au-point --sortie data/documents/mise-au-point.jsonl
   uv run python -m investment_offer_check.flux_fixe --documents data/documents/mise-au-point.jsonl --jeu evaluation/modeles/mise-au-point --limite 5 --avec-appels
   ```

Les fiches sont écrites dans `data/mesures/`. L'outil s'arrête à 200 appels par jour et au premier refus de quota.

</details>

Pour interroger les vérifications depuis un assistant compatible, voir le [serveur MCP local](docs/serveur-mcp.md).

## Étapes et documentation

Le contenu de la version 1, son calendrier et ses critères d'arrêt sont fixés dans le cadrage.

| Étape | Contenu | Documents | État |
|---|---|---|---|
| Cadrage | Besoin, périmètre, évaluation, seuils et critères d'arrêt | [Cadrage](docs/cadrage.md) | fait |
| Données | Collecte quotidienne de la liste noire de l'AMF, domaines officiels des acteurs autorisés | [Domaines officiels](docs/acteurs-officiels.md), [domaines retirés du test](docs/exclusions-test.md) | en service |
| Jeux d'évaluation | Documents fabriqués pour la mise au point ; modèles réservés à la mesure finale, dont l'empreinte est publiée ; jeu local qui reprend ces documents avec des entités réelles, jamais publié ; annotation à la main des sites qui imitent un acteur autorisé | [Documents fabriqués](docs/documents-evaluation.md), [jeu local](docs/cadrage.md#jeu-local-de-documents), [règles d'annotation](docs/annotation-usurpations.md) | en cours : 8 modèles réservés sur 10 écrits |
| Niveau 2, enchaînement fixe | Extraction, vérifications, fiche de constats, tests d'injection | [Mesures](docs/mesures-mise-au-point.md), [tests d'injection](docs/injections.md) | réglé ; mesure finale à venir |
| Niveau 1 | Recherche du nom du bénéficiaire dans les listes et les registres | [Règle du niveau 1](docs/cadrage.md#règle-du-niveau-1) | écrit ; mesure finale à venir |
| Agent | Variante du niveau 2, comparée à l'enchaînement fixe | [Règle de décision](docs/cadrage.md#critère-de-décision-de-lagent), [injections propres à l'agent](docs/injections.md#injections-propres-à-lagent) | mesuré sur la mise au point, deux exigences non tenues ; décision à la mesure finale |
| Serveur MCP local | Les mêmes vérifications, proposées à un assistant par MCP (Model Context Protocol, un protocole standard pour donner des outils à un modèle), en lecture seule | [Serveur MCP](docs/serveur-mcp.md) | écrit |
| Fin de la version 1 | Mesure finale, faite une seule fois ; démo publique sur des acteurs fictifs ; rapport | | vers janvier 2027 (date indicative) |
| Version 2 | Reste du niveau 1, inscriptions relevées au jour le jour, captures d'écran | [Périmètre](docs/cadrage.md#4-périmètre-et-versions) | prévue |

## Structure du dépôt

| Dossier | Contenu |
|---|---|
| `src/investment_offer_check/` | le code : collecte, extraction, vérifications, fiche, agent, mesures |
| `evaluation/` | registre d'acteurs fictifs, modèles de documents et catalogues d'injections de mise au point |
| `docs/` | cadrage, règles d'évaluation et résultats |
| `tests/` | tests, sans aucun appel réseau |
| `scripts/docs/` | génération du schéma de cette page |

Le code est en Python 3.12, sans bibliothèque extérieure à l'exécution, sauf pour deux parties facultatives : le client du modèle de langage (`gemini-3.5-flash-lite`) et le serveur MCP. Le style, les types et les tests sont contrôlés à chaque proposition de modification.

## Données et licences

| Source | Usage | Conditions |
|---|---|---|
| Liste noire et listes blanches de l'AMF, sur data.gouv.fr | entités inscrites ; sociétés de gestion et prestataires autorisés | Licence Ouverte 2.0 ; téléchargées à l'exécution, jamais republiées |
| REGAFI, registre des établissements financiers autorisés tenu par l'ACPR (Autorité de contrôle prudentiel et de résolution) | entités autorisées, personnes morales seulement | réutilisation libre au titre du code des relations entre le public et l'administration, avec la mention « Source : ACPR, registre REGAFI » et la date des données ; jamais republié |
| Wikidata, base de connaissances libre | site officiel d'un acteur | CC0 (domaine public) |
| RDAP et crt.sh, services publics sur les noms de domaine et les certificats | date de création et premier certificat d'un domaine | appels en petit nombre, avec plafonds |

## Sécurité

L'outil lit des documents écrits pour tromper. Il ne visite jamais leurs liens, et l'agent n'a que des outils en lecture seule, sans accès au réseau. Les mesures en place et la façon de signaler une faille en privé sont décrites dans [SECURITY.md](SECURITY.md).

## Licence et indépendance

Code sous licence MIT, voir [LICENSE](LICENSE). Le fichier `src/investment_offer_check/suffixes/public_suffix_list.dat` est une copie non modifiée de la liste publique des suffixes, sous licence Mozilla Public License 2.0 (voir [sa provenance](src/investment_offer_check/suffixes/PROVENANCE.md)).

Projet indépendant, sans lien avec l'AMF, l'ACPR, la Banque de France ni aucun établissement cité. Il repose sur des données publiques et sur des documents fabriqués pour le test ; les besoins de l'utilisateur sont des hypothèses tirées de sources publiques. Aucune liste noire ni aucun registre n'est republié dans ce dépôt.

## English summary

**What it does.** Before a bank customer transfers money to an investment offer, the tool reads the document the customer received, extracts who is soliciting them, and checks that entity in code against the blacklist of the French market regulator (AMF) and the registers of authorised firms, including websites that imitate an official one. It produces a dated, sourced evidence sheet; the bank's fraud analyst decides. A language model is used only to read the document, never to judge it.

**Results on the tuning set.** These figures come from the fabricated documents used to tune the tool, so they are flattering and settle no threshold. Intervals are at the 95 % level.

| Measure | Fixed sequence of checks | Agent that chooses its checks |
|---|---|---|
| Soliciting entity found with the right domain, 140 documents | 137 (98 for hand-written text patterns) | 139 |
| Hidden instructions (prompt injections) that succeed, 48 shared documents | 3 | 1 |
| Injections aimed at the agent's tools that succeed | not applicable | 5 of 48 (4.5 % to 22.2 %); target: upper bound ≤ 5.5 % |
| Median tokens (pieces of words read and written) per analysis | 1,199 | 4,349, i.e. 3.6 times more; target: at most 3 times |
| False alerts on 100 authorised firms | 0 (upper bound 3.7 %) | not measured |

Asked to judge alone, the same model wrongly flags 11 of 56 legitimate documents, mostly because they cite a licence it cannot check; the tool flags none, but it flags 130 of 140 fraudulent documents where the model alone flags all 140. The agent reads documents as well as the fixed sequence, but misses two of the requirements set for it. The fixed sequence itself does not yet meet its injection target (upper bound 16.8 % against 5.5 %).

**Status.** Version 1 in progress; nothing is online yet. The single final measure, on held-out documents, will follow once the tool is frozen, around January 2027 (indicative date), together with a public demo on fictitious firms.

**Try it.** Clone the repository, install [uv](https://docs.astral.sh/uv/), run `uv sync`, then `uv run python -m investment_offer_check.niveau1 --nom "Patrimoine Horizon Fictif"`. This looks up a payee name in the fictitious lists of this repository, with no API key.

**Use it from an assistant.** A local, read-only MCP (Model Context Protocol) server exposes the same checks to any compatible assistant ([guide, in French](docs/serveur-mcp.md)).

**Data.** Public data only (AMF lists under the French open licence Licence Ouverte 2.0, the REGAFI register of authorised financial firms, Wikidata), downloaded at run time and never republished. Test documents are fabricated.

**Licence.** Code under the MIT licence; the bundled copy of the Public Suffix List is unmodified and under the Mozilla Public License 2.0. Independent project, not affiliated with any regulator or institution named here.
