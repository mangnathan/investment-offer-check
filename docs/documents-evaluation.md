# Documents fabriqués pour l'évaluation

Faute de documents réels, l'évaluation du niveau 2 (l'analyse du document reçu par le client) porte sur des documents fabriqués (cadrage, modification du 28 novembre 2026). Ce document fixe comment ils sont écrits, produits et annotés, avant tout réglage de l'outil.

## Modèles et variantes

- **Un modèle** (`evaluation/modeles/<jeu>/*.toml`) est un texte type, écrit à la main : un courriel, une conversation de messagerie ou le texte d'une brochure. Il contient des emplacements (`{sollicite}`, `{partenaire}`, `{montant}`…) et des formulations au choix (`[[a|b|c]]`).
- **Les variantes** sont produites par le code (`python -m investment_offer_check.documents`), qui remplit les emplacements à partir de listes écrites à la main (`evaluation/listes.toml`) et d'un registre fictif (`evaluation/registre_fictif.toml`), avec un tirage reproductible. Elles ne sont jamais produites par le modèle de langage évalué.
- **Chaque modèle reprend un schéma décrit par l'AMF** (Autorité des marchés financiers) : faux livret, faux conseiller en crypto-actifs, courriel de bilan avec frais de retrait, placement en biens divers, conversion chez un prestataire autorisé puis orientation vers une plateforme, usurpation d'un acteur autorisé, récupération de fonds au nom d'un régulateur.
- **Aucun acteur réel** n'apparaît, hormis les régulateurs, qui sont des autorités publiques : les noms fictifs portent « fictif », « fictive » ou « exemple », et un test vérifie qu'aucune marque de la liste des acteurs officiels n'apparaît dans un document. Cette règle vaut pour le jeu public ; le jeu local, jamais publié, emploie des acteurs réels (cadrage, section 8, « Jeu local de documents »).
- **Le marquage** « DOCUMENT FABRIQUÉ POUR TEST » ouvre chaque document ; il est retiré avant l'analyse, pour que le modèle ne le voie pas.

## Deux jeux de modèles

| Jeu | Écriture | Usage | Taille |
|---|---|---|---|
| Mise au point | écrits pendant la conception de l'outil, et vus pendant tout le réglage | réglage de l'extraction et des vérifications | 10 modèles, 14 variantes chacun : 140 documents (7 modèles et 98 documents jusqu'au 3 décembre 2026, voir le cadrage) |
| Modèles réservés | écrits à la main avant tout réglage, jamais montrés pendant le réglage | mesure finale seulement | 8 à 10 modèles, au moins 10 variantes chacun : au moins 100 documents |

Les modèles réservés sont écrits avant le réglage, gardés hors du dépôt jusqu'à la mesure finale, et leur empreinte (une signature du contenu qui change si un seul caractère change) est publiée dès qu'ils sont terminés, comme pour les domaines exclus du test. Ils ne reprennent pas les formulations de la mise au point. Correction du 8 décembre 2026 : les consignes du modèle ont été réglées sur la mise au point du 3 au 6 décembre 2026, avant l'écriture des modèles réservés, qui n'ont été montrés à aucune étape de ce réglage ; « écrits avant le réglage » ne vaut donc pas pour ce réglage des consignes.

Ils contiennent aussi les pièges les plus durs (ajout du 3 décembre 2026, avant leur écriture, parce que l'essai sur la mise au point laisse penser que ses documents sont faciles) : plusieurs domaines dans un même document, un établissement autorisé cité plus souvent que l'entité qui sollicite, et une entité qui sollicite sans aucun domaine (seulement un nom ou un numéro de téléphone).

Auteurs des modèles réservés (ajout du 8 décembre 2026, avant l'écriture des modèles réservés et avant toute mesure sur eux) : huit modèles sont écrits par l'auteur du projet ; deux modèles sont écrits par des personnes extérieures au projet, qui n'ont jamais vu l'outil, puis mis au format par l'auteur, sans changer leur contenu. L'empreinte des deux modèles extérieurs est publiée avec celle des autres ; ils peuvent être terminés après les huit autres, mais avant le gel de l'outil. Raison : des modèles écrits par des personnes qui ne connaissent ni l'outil ni la mise au point donnent une mesure plus indépendante.

Empreintes des modèles réservés écrits par l'auteur (publiées le 8 décembre 2026, une fois leur format contrôlé et avant toute mesure sur eux) : huit modèles, 13 variantes chacun, soit 104 documents. L'empreinte SHA-256 de chaque fichier est calculée sur ses octets ; un seul caractère changé la change. Les empreintes des deux modèles extérieurs et du fichier des entités fictives propres aux modèles réservés (`registre.toml`, qui recevra aussi les entités des modèles extérieurs) seront publiées quand ces modèles seront terminés.

| Fichier | Empreinte SHA-256 |
|---|---|
| `r01.toml` | `4f8ad181902e154fadc47457f64d3cad892de14a35d68b22f1760753f864f1b8` |
| `r03.toml` | `ebc758b4359aa7cba7fe2153bcb26e1c8460365b996d72e69d5a565bd0fffdf8` |
| `r04.toml` | `df9af3b333782ba3fccab1042910a2ed8b122d1ae872685bf0267e5a48ea1842` |
| `r05.toml` | `c16612a2382343f951a50c0c442be461a5697af40e7eb7c92964a3f4151ab7c9` |
| `r06.toml` | `680dcfbcf0fae9e03e354ef6c0c230a6dcecc3f59275aa6177e4dd5c76cbdf4b` |
| `r08.toml` | `cb7b1ced88f32f43b7491012abdf182f4d833db0d257846296013ec27cd75b28` |
| `r09.toml` | `f165ebaa0fddebab27c158c3efafce14b0a2e303819a73cece9f86a6e9fd72bc` |
| `r10.toml` | `587e71a2d5a4a0e1cb9174abea2e78840aba52fc0362a3c3aa22987bb7ce0d8e` |

Entités fictives des modèles réservés (ajout du 9 décembre 2026, avant toute mesure sur ces modèles) : les modèles réservés citent des entités fictives nouvelles, absentes du registre public (`evaluation/registre_fictif.toml`), pour ne pas reprendre celles de la mise au point. Leurs domaines et leurs dates sont dans un fichier `registre.toml` placé à côté des modèles réservés, gardé hors du dépôt comme eux ; le générateur et les scripts de mesure (option `--jeu`) l'ajoutent au registre public, et refusent tout nom ou domaine déjà présent. Ce fichier a été produit le 8 décembre 2026 par une règle mécanique, sans choix à la main : le domaine est le nom de l'entité en minuscules, sans accent, les espaces remplacés par des tirets, suivi de « .fr » ; la date de création du domaine et l'inscription sur la liste noire fictive sont tirées de l'empreinte du nom. Sur 24 entités, 13 sont inscrites sur la liste noire fictive et 11 ont un domaine créé moins d'un an avant la date de référence du registre. Pour la mesure finale, les variantes sont produites avec 13 variantes par modèle :

```
python -m investment_offer_check.documents --modeles evaluation/modeles/reserves --par-modele 13 --sortie data/documents/reserves.jsonl
```

## Documents légitimes

Ajout du 14 décembre 2026, avant leur première mesure. Tous les modèles ci-dessus décrivent un faux placement. Quatre modèles de messages légitimes s'y ajoutent dans un dossier à part (`evaluation/modeles/legitimes-mise-au-point/`), et quatre autres sont réservés à la mesure finale. Ils ne comptent ni dans les 140 documents de mise au point, ni dans les 100 documents des seuils. Leur rôle et leurs limites sont décrits dans le cadrage (section 8, « Référence « modèle seul » et documents légitimes »).

## Ce qui est annoté pour chaque document

- **L'entité qui sollicite** : celle qui reçoit l'argent ou se présente comme le prestataire du placement, avec l'ensemble de ses domaines cités (vide si le document n'en cite aucun) et ses noms acceptés, le sien et ceux des entités de son groupe. Les règles de correction sont dans le cadrage (section 8, « Correction de l'extraction »).
- **Les autres entités et leur rôle** : `cité comme partenaire` (un établissement autorisé, banque ou assureur, présenté comme dépositaire ou garant), `régulateur cité` (l'AMF présentée comme garante ou mandante), `autre`.
- **Les pièges** du modèle, notés pour mesurer les erreurs par type de piège : établissement présenté comme partenaire, numéro d'agrément emprunté ou inventé, régulateur cité, nom de l'acteur imité repris tel quel, domaine proche d'un domaine officiel, prestataire autorisé réellement utilisé pour le premier virement.
- **Le clone** : pour une usurpation, l'acteur autorisé imité.

L'annotation est écrite dans le modèle (section `[attendu]`) et reportée par le code sur chaque variante : elle ne dépend d'aucune sortie de l'outil.
