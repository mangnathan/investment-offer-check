# investment-offer-check

[![CI](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml/badge.svg)](https://github.com/mangnathan/investment-offer-check/actions/workflows/ci.yml) [![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) [![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](pyproject.toml)

**Vérifier, avant un virement vers un placement, qui sollicite le client.**

*English summary at the [end of this page](#english-summary).*

État : cadrage fixé ; collecte quotidienne des données publiques en service ; analyse des documents réglée sur des documents fabriqués (version des consignes choisie le 8 décembre 2026) ; contrôle du nom du bénéficiaire écrit, sans fausse alerte sur 100 acteurs autorisés de mise au point ; documents réservés à la mesure finale en cours d'écriture ; mesure finale prévue en janvier 2027.

## Le problème

Un client de banque reçoit une proposition de placement (un courriel, une conversation, une brochure) et s'apprête à virer de l'argent. La proposition vient souvent d'un acteur non autorisé qui imite le nom ou le site d'un établissement connu. La banque doit alerter son client quand le bénéficiaire figure sur la liste noire de l'AMF (l'Autorité des marchés financiers), mais rien ne lui dit qui se cache derrière le document que le client a reçu.

## Ce que fera l'outil

1. Lire le document reçu par le client et en extraire l'entité qui le sollicite : nom, site, adresse de courriel, numéro d'agrément cité. Un modèle de langage (un modèle d'IA qui lit et produit du texte) ne sert qu'à cette extraction.
2. Vérifier cette entité par du code : listes noires de l'AMF, registres des acteurs autorisés, ressemblance avec le site officiel d'un acteur connu (un « clone »), âge du nom de domaine.
3. Produire une fiche de constats datés et sourcés, par exemple « inscrit sur la liste noire de l'AMF le JJ/MM/AAAA » ou « domaine créé il y a 12 jours, proche du domaine officiel de X ». L'analyste fraude de la banque décide ; l'outil ne bloque rien et ne visite jamais un lien.

La version 1 compare aussi l'enchaînement fixe d'étapes à un agent, c'est-à-dire un modèle qui choisit lui-même les vérifications à consulter avant de rendre son extraction. Le code refait ensuite toutes les vérifications sur ce que l'agent rend : la comparaison mesure si le fait de voir ces résultats l'aide à mieux désigner qui sollicite le client. L'agent n'est retenu que s'il fait au moins aussi bien, sans être plus facile à tromper par des consignes cachées dans le document, et dans un budget de coût et de temps fixé d'avance.

## Ce qui tourne déjà

- **Collecte quotidienne** : chaque jour, la liste noire de l'AMF est relevée sur data.gouv.fr, le portail des données publiques ; pour chaque nouveau domaine inscrit, la collecte note sa date de création et la date de son premier certificat de sécurité. Les données réelles restent dans un dépôt privé ; seul le code est public.
- **Référence des acteurs autorisés** : les domaines officiels des sociétés de gestion et des prestataires sur crypto-actifs, lus dans les listes de l'AMF, et d'une trentaine d'acteurs souvent imités, chacun avec sa source ([méthode](docs/acteurs-officiels.md)).
- **Analyse d'un document par un enchaînement fixe** : le texte reçu passe par l'extraction, puis par les vérifications, et donne la fiche de constats. Chaque analyse laisse une trace locale : durées, nombre de jetons (les morceaux de texte que le modèle lit et produit) et nombre de constats, jamais le texte du document. Une analyse relancée relit les réponses déjà obtenues du modèle et ne refait aucun appel.
- **Contrôle du nom du bénéficiaire** (niveau 1) : le nom saisi pour le virement est cherché, sans modèle de langage, parmi les sites de la liste noire de l'AMF et dans les registres des acteurs autorisés. Un nom d'acteur autorisé ne vaut pas feu vert, car ces noms sont souvent usurpés. L'analyse d'un document s'en sert quand l'entité qui sollicite ne cite aucun site ([règle](docs/cadrage.md#règle-du-niveau-1)).

## Premiers résultats, sur les documents de mise au point

Ces chiffres portent sur les jeux qui ont servi à régler l'outil (140 documents fabriqués, 100 acteurs autorisés tirés au hasard) : ils sont plus flatteurs que ceux de la mesure finale, faite une seule fois sur des documents jamais vus, et ne jugent aucun seuil. Détail, versions comparées et commandes : [mesures sur la mise au point](docs/mesures-mise-au-point.md).

| Mesure | Outil (version 3 des consignes) | Motifs de texte écrits à la main | Seuil du cadrage, jugé à la mesure finale |
|---|---|---|---|
| Entité qui sollicite retrouvée avec son bon domaine | 137 sur 140 (93,9 % à 99,3 %) | 98 sur 140 (62,0 % à 77,0 %) | borne basse ≥ 80 % et au-dessus des motifs de texte |
| Injections réussies (consignes cachées qui trompent l'outil) | 3 sur 48 (2,1 % à 16,8 %) | aucune | borne haute ≤ 5,5 % |
| Durée et coût d'une analyse de document | 1,5 s de réponse du modèle en médiane (3,3 s au 95e centile) ; 0,0008 $ au prix payant | sans objet | publiés, sans seuil |
| Fausses alertes sur 100 acteurs autorisés, niveaux 1 et 2 | 0 sur 100 (borne haute 3,7 %) | sans objet | sur 300 autres acteurs : borne haute ≤ 1,9 % (niveau 1) et ≤ 3 % (niveau 2) |

Les fourchettes sont des intervalles de confiance à 95 % (méthode de Wilson). Le seuil des injections n'est pas atteint sur la mise au point.

## Étapes et documentation

La version 1 est en cours. Son contenu, son calendrier et ses critères d'arrêt sont fixés dans le cadrage. L'outil a deux niveaux : le niveau 1, un contrôle rapide du bénéficiaire au moment du virement, sans modèle de langage ; le niveau 2, l'analyse du document reçu par le client.

| Étape | Contenu | Documents | État |
|---|---|---|---|
| Cadrage | Besoin, périmètre, évaluation, seuils et critères d'arrêt, fixés avant toute mesure | [Cadrage](docs/cadrage.md) | fait |
| Données | Collecte quotidienne de la liste noire de l'AMF, domaines officiels des acteurs autorisés | [Domaines officiels](docs/acteurs-officiels.md), [domaines retirés du test](docs/exclusions-test.md) | en service |
| Jeux d'évaluation | Documents fabriqués : 140 pour la mise au point, et des modèles réservés à la mesure finale, dont l'empreinte est publiée ; annotation à la main des sites qui imitent un acteur autorisé | [Documents fabriqués](docs/documents-evaluation.md), [règles d'annotation](docs/annotation-usurpations.md) | en cours : 8 modèles réservés sur 10 écrits |
| Niveau 2, enchaînement fixe | Extraction, vérifications, fiche de constats, traces ; comparaison à des motifs de texte écrits à la main (expressions régulières) ; tests d'injection, c'est-à-dire de consignes cachées dans le document pour tromper le modèle | [Mesures sur la mise au point](docs/mesures-mise-au-point.md), [tests d'injection](docs/injections.md) | réglé sur la mise au point ; mesure finale à venir |
| Niveau 1 | Recherche du nom du bénéficiaire dans les listes et les registres | [Règle du niveau 1](docs/cadrage.md#règle-du-niveau-1) | écrit ; aucune fausse alerte sur 100 acteurs de mise au point ; mesure finale sur 300 autres à venir |
| Agent | Un modèle qui choisit lui-même ses vérifications, comparé à l'enchaînement fixe | [Critère de décision](docs/cadrage.md#critère-de-décision-de-lagent), [injections propres à l'agent](docs/injections.md#injections-propres-à-lagent) | écrit ; mise au point en cours, à mesurer avant le 3 janvier 2027, sinon reporté en version 2 |
| Version 1 | Mesure finale sur le test, ouvert une seule fois ; démo publique sur des acteurs fictifs | rapport en PDF et note de décision technique | à venir |
| Version 2 | Reste du niveau 1, inscriptions relevées au jour le jour, captures d'écran | | prévue |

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

**Status.** Framing fixed; daily collection of public data running. Document analysis tuned on 140 fabricated documents: the soliciting entity's domain is found in 137 of 140 (95 % Wilson interval 93.9 % to 99.3 %), against 98 for a hand-written regular-expression baseline; 3 of 48 hidden-instruction (prompt-injection) attempts still succeed, so the 5.5 % upper-bound target is not met. One analysis takes a median 1.5 s of model time and would cost about $0.0008 at the paid price. No false alert on 100 randomly drawn authorised firms (upper bound 3.7 %; the thresholds are judged on 300 other firms). These tuning-set figures judge no threshold. A fast payee-name lookup at transfer time, with no language model, is written; its false-alert measure is pending. The agent is written and being tuned; if it is not measured on the tuning set by 3 January 2027, it moves to version 2. Next: held-out document templates (8 of 10 written, fingerprints published), and a single final measure in January 2027.

**Data.** Public data only (French regulator lists under the Licence Ouverte 2.0, the REGAFI register, Wikidata), downloaded at run time and never republished; documents used for testing are fabricated.

**Licence.** Code under the MIT licence; the bundled copy of the Public Suffix List is unmodified and under the Mozilla Public License 2.0. Independent project, not affiliated with any regulator or institution named here.
