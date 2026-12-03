# investment-offer-check

[![CI](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml/badge.svg)](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml) [![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) [![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](pyproject.toml)

**Vérifier, avant un virement vers un placement, qui sollicite le client.**

*English summary at the [end of this page](#english-summary).*

État : cadrage fixé ; collecte quotidienne des données publiques en service ; analyse des documents écrite, en cours de mise au point sur des documents fabriqués.

## Le problème

Un client de banque reçoit une proposition de placement (un courriel, une conversation, une brochure) et s'apprête à virer de l'argent. La proposition vient souvent d'un acteur non autorisé qui imite le nom ou le site d'un établissement connu. La banque doit alerter son client quand le bénéficiaire figure sur la liste noire de l'AMF (l'Autorité des marchés financiers), mais rien ne lui dit qui se cache derrière le document que le client a reçu.

## Ce que fera l'outil

1. Lire le document reçu par le client et en extraire l'entité qui le sollicite : nom, site, adresse de courriel, numéro d'agrément cité. Un modèle de langage (un modèle d'IA qui lit et produit du texte) ne sert qu'à cette extraction.
2. Vérifier cette entité par du code : listes noires de l'AMF, registres des acteurs autorisés, ressemblance avec le site officiel d'un acteur connu (un « clone »), âge du nom de domaine.
3. Produire une fiche de constats datés et sourcés, par exemple « inscrit sur la liste noire de l'AMF le JJ/MM/AAAA » ou « domaine créé il y a 12 jours, proche du domaine officiel de X ». L'analyste fraude de la banque décide ; l'outil ne bloque rien et ne visite jamais un lien.

La version 1 compare aussi deux façons de mener ces vérifications : un enchaînement fixe d'étapes, et un agent, c'est-à-dire un modèle qui choisit lui-même les vérifications à faire. L'agent n'est retenu que s'il fait au moins aussi bien, sans être plus facile à tromper par des consignes cachées dans le document, et dans un budget de coût et de temps fixé d'avance.

## Ce qui tourne déjà

- **Collecte quotidienne** : chaque jour, la liste noire de l'AMF est relevée sur data.gouv.fr, le portail des données publiques ; pour chaque nouveau domaine inscrit, la collecte note sa date de création et la date de son premier certificat de sécurité. Les données réelles restent dans un dépôt privé ; seul le code est public.
- **Référence des acteurs autorisés** : les domaines officiels des sociétés de gestion et des prestataires sur crypto-actifs, lus dans les listes de l'AMF, et d'une trentaine d'acteurs souvent imités, chacun avec sa source ([méthode](docs/acteurs-officiels.md)).
- **Analyse d'un document par un enchaînement fixe** : le texte reçu passe par l'extraction, puis par les vérifications, et donne la fiche de constats. Chaque analyse laisse une trace locale : durées, nombre de jetons (les morceaux de texte que le modèle lit et produit) et nombre de constats, jamais le texte du document. Une analyse relancée relit les réponses déjà obtenues du modèle et ne refait aucun appel.

## Avancement et prochaines étapes

La version 1 est en cours. Son contenu, son calendrier et ses critères d'arrêt sont fixés dans le [cadrage](docs/cadrage.md). L'outil a deux niveaux : le niveau 1, un contrôle rapide du bénéficiaire au moment du virement, sans modèle de langage ; le niveau 2, l'analyse du document reçu par le client.

| Étape | État |
|---|---|
| Cadrage : besoin, périmètre, seuils et critères d'arrêt, écrits avant toute mesure | fait |
| Collecte quotidienne de la liste noire de l'AMF | en service |
| Relevé des domaines inscrits en 2026, qui forment le test final | en cours |
| Domaines officiels des acteurs autorisés | fait ; 8 domaines restent à vérifier à la main |
| Documents fabriqués pour la mise au point | 98 documents prêts ; les modèles réservés au test final sont à écrire |
| Annotation à la main des sites qui imitent un acteur autorisé | en cours |
| Niveau 2 en enchaînement fixe : extraction, vérifications, fiche de constats, traces | écrit ; mesure sur la mise au point en cours |
| Extraction par expressions régulières (des motifs de texte écrits à la main), à laquelle le modèle est comparé | à venir |
| Tests d'injection : des consignes cachées dans le document pour tromper le modèle | à venir |
| Niveau 1, réduit à la recherche du nom du bénéficiaire dans les listes et les registres | à venir |
| Agent qui choisit ses vérifications, comparé à l'enchaînement fixe, avec des outils en lecture seule exposés par MCP (un protocole standard pour mettre des outils à la disposition d'un modèle) | à venir si l'enchaînement fixe est prêt à temps, sinon en version 2 |
| Mesure finale sur le test, ouvert une seule fois | à venir |
| Démo publique sur des acteurs fictifs, rapport et note de décision | à venir |

La version 2 reprendra le reste du niveau 1, l'évaluation sur les inscriptions relevées au jour le jour par la collecte, et les captures d'écran.

## Documents

- [Cadrage](docs/cadrage.md) : besoin, périmètre de la version 1, données et contraintes juridiques, évaluation, seuils et critères d'arrêt, fixés avant toute mesure, avec l'historique daté de leurs modifications.
- [Règles d'annotation des usurpations](docs/annotation-usurpations.md) : comment l'acteur imité par un site est noté à la main, pour mesurer la reconnaissance des clones.
- [Domaines officiels des acteurs autorisés](docs/acteurs-officiels.md) : sources, vérification et statut de chaque domaine.
- [Domaines retirés du test](docs/exclusions-test.md) : empreinte de la liste des domaines vus pendant l'étude de faisabilité.

## Données et licences

| Source | Usage | Conditions |
|---|---|---|
| Liste noire et listes blanches de l'AMF, sur data.gouv.fr | entités inscrites ; sociétés de gestion et prestataires autorisés | Licence Ouverte 2.0 ; téléchargées à l'exécution, jamais republiées |
| REGAFI, registre des établissements financiers autorisés tenu par l'ACPR (Autorité de contrôle prudentiel et de résolution) | entités autorisées, personnes morales seulement | réutilisation libre au titre du code des relations entre le public et l'administration, avec la mention « Source : ACPR, registre REGAFI » et la date des données ; jamais republié |
| Wikidata, base de connaissances libre | site officiel d'un acteur | CC0 (domaine public) |
| RDAP et crt.sh, services publics sur les noms de domaine et les certificats | date de création et premier certificat d'un domaine | appels en petit nombre, avec plafonds |

## Licence et indépendance

Code sous licence MIT, voir [LICENSE](LICENSE). Le fichier `src/investment_offer_check/suffixes/public_suffix_list.dat` est une copie non modifiée de la liste publique des suffixes, sous licence Mozilla Public License 2.0 (voir [sa provenance](src/investment_offer_check/suffixes/PROVENANCE.md)).

Projet indépendant, sans lien avec l'AMF, l'ACPR, la Banque de France ni aucun établissement cité. Il repose sur des données publiques et sur des documents fabriqués pour le test ; les besoins de l'utilisateur sont des hypothèses tirées de sources publiques. Aucune liste noire ni aucun registre n'est republié dans ce dépôt.

## English summary

**What it does.** Before a bank customer transfers money to an investment offer, the tool reads the document the customer received, extracts who is soliciting them, and checks that entity in code against the French market regulator's blacklist and the registers of authorised firms, including look-alikes of official websites. It produces a dated, sourced evidence sheet; the bank's fraud analyst decides. Version 1 also compares a fixed sequence of checks with an agent that chooses its own checks, under a decision rule written before any measurement.

**Status.** Framing fixed; daily collection of public data running; document analysis written, being tuned on fabricated documents. Next: a regular-expression baseline for the extraction, prompt-injection tests, a fast name lookup at transfer time, then, if time allows, the agent comparison, and a single final measure on a held-out 2026 test set.

**Data.** Public data only (French regulator lists under the Licence Ouverte 2.0, the REGAFI register, Wikidata), downloaded at run time and never republished; documents used for testing are fabricated.

**Licence.** Code under the MIT licence; the bundled copy of the Public Suffix List is unmodified and under the Mozilla Public License 2.0. Independent project, not affiliated with any regulator or institution named here.
