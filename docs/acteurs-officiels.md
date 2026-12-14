# Domaines officiels des acteurs autorisés

L'outil reconnaît un clone en comparant un domaine suspect aux domaines officiels d'acteurs autorisés (par exemple `banque-fictive-invest.com` face à `banquefictive.fr`). Ce document décrit d'où viennent ces domaines. La référence est gelée avant l'annotation du test (cadrage, section 8).

## Deux sources

**1. Les listes de l'AMF, lues à l'exécution.** Les listes des sociétés de gestion de portefeuille agréées et des prestataires de services sur crypto-actifs, publiées par l'AMF (Autorité des marchés financiers) sur data.gouv.fr sous Licence Ouverte 2.0, contiennent un champ « site internet ». Elles sont téléchargées et lues à l'exécution, jamais recopiées dans ce dépôt (cadrage, section 5). Au 2 décembre 2026 : 395 sociétés de gestion et 146 prestataires sur crypto-actifs avec un site utilisable ; les prestataires radiés sont gardés, car le clone d'un ancien prestataire enregistré reste un clone.

**2. Une liste versionnée, faite à la main** (`src/investment_offer_check/acteurs_officiels.toml`) : 29 acteurs souvent imités dont le site ne figure dans aucune liste de l'AMF (banques, assureurs, néobanques, acteurs étrangers), et 3 régulateurs (`amf-france.org`, `banque-france.fr`, qui couvre `acpr.banque-france.fr`, et `regafi.fr`), pour le piège du faux régulateur.

## Choix des 29 acteurs

- Les marques des établissements régulés de REGAFI (la liste officielle des établissements financiers autorisés en France, téléchargée le 2 décembre 2026 en ne gardant que les personnes morales) ont été cherchées dans les domaines d'usurpation de la mise au point : inscriptions sur la liste noire de l'AMF jusqu'au 31 décembre 2025 seulement. Les mots trop courants (« euro », « trade », « solution »…) ont été écartés.
- Les acteurs des 20 premiers domaines annotés à la main ont été ajoutés.
- Aucun domaine inscrit en 2026 n'a été lu pour ce choix. Réserve : lors de l'étude de faisabilité, le 27 novembre 2026, des noms de marques avaient été comptés sur la liste entière, 2026 compris ; ce comptage n'a pas servi au choix.

## Marques des listes de l'AMF

Ajout du 14 décembre 2026, pendant la mise au point et avant le gel de l'outil. Jusque-là, seule la marque des 29 acteurs faits à la main était cherchée à l'intérieur d'un domaine : un site qui ajoute un mot au nom d'une société de gestion (`gestion-fictive-clients.com`) n'était pas reconnu.

- **Marque** : la partie propre du domaine officiel donné par la liste (`gestion-fictive` pour `gestion-fictive.fr`), sans tiret. Elle est cherchée comme celle des 29 acteurs : n'importe où dans le domaine à partir de 5 caractères, comme mot entier en dessous.
- **Même nom, autre extension** : un domaine qui porte exactement le nom d'un domaine officiel avec une autre extension est signalé pour tous les acteurs.
- **Marques courantes** : certaines marques ne sont pas cherchées à l'intérieur d'un domaine, parce qu'un site de placement peut les contenir sans viser cet acteur : un mot du dictionnaire ou du métier, un morceau de mot courant, ou un assemblage dû au hasard (« agestion » dans « alpha-gestion »). La liste est dans `src/investment_offer_check/acteurs.py` (`MARQUES_COURANTES`), avec un exemple de mot pour chaque cas qui n'est pas évident. Elle a été établie en relisant toutes les marques des deux listes et leurs correspondances dans les domaines de mise au point, sans lire aucun domaine inscrit en 2026.
- **Limites** : un clone d'un acteur dont la marque est courante n'est reconnu que si son domaine porte le même nom, ou en diffère d'au plus 2 caractères quand ce nom en a au moins 6. Le tri des marques est un jugement humain ; une marque oubliée peut produire une fausse ressemblance.

## Vérification de chaque domaine

1. **Registre** : l'entité est identifiée dans REGAFI (nom exact, identifiant, et SIREN, le numéro qui identifie une entreprise française, quand il existe). Source : ACPR, registre REGAFI, données du 02/12/2026.
2. **Wikidata** (base de connaissances libre, sous licence CC0) : le site officiel de l'entité, trouvé d'abord par son identifiant officiel (SIREN ou identifiant d'entité juridique), sinon par son nom.
3. **Page de mentions légales** du site : on y cherche le SIREN du registre, à défaut le nom exact de l'entité.

Chaque domaine porte un statut :

| Statut | Sens | Nombre |
|---|---|---|
| recoupé par SIREN | la page légale du site donne le SIREN du registre | 13 |
| recoupé par le nom | la page légale nomme l'entité (acteurs étrangers sans SIREN, ou page sans numéro) | 8 |
| Wikidata seulement | domaine secondaire donné par Wikidata, sans page lue | 7 |
| à vérifier | page légale refusée ou introuvable, ou entité non nommée : rien n'est deviné | 8 |

Deux recoupements par le nom sont faibles : CCF (nom de trois lettres, trouvé sur une page de tarifs) et Nordea (nom trouvé sur la page d'accueil). Les domaines « à vérifier » sont vérifiés à la main, dans un navigateur, avant le gel ; leur statut est mis à jour par un commit. Allianz l'a été le 2 décembre 2026 (version 2 du fichier) : sa page légale, lue dans un navigateur parce que le site refuse les lecteurs automatiques, nomme Allianz Banque ; l'adresse exacte de la page n'a pas été relevée. Les 8 autres restent « à vérifier » ; l'outil s'en sert, et le rapport en donne le nombre.

## Appels faits le 2 décembre 2026

4 téléchargements sur data.gouv.fr, 1 extraction filtrée de REGAFI, 9 appels à Wikidata, 53 pages lues sur les sites officiels des acteurs et une tentative de plus sur le site de Revolut, refusée. Aucun site de la liste noire n'a été visité.
