# Documents fabriqués pour l'évaluation

Faute de documents réels, l'évaluation du niveau 2 (l'analyse du document reçu par le client) porte sur des documents fabriqués (cadrage, modification du 28 novembre 2026). Ce document fixe comment ils sont écrits, produits et annotés, avant tout réglage de l'outil.

## Modèles et variantes

- **Un modèle** (`evaluation/modeles/<jeu>/*.toml`) est un texte type, écrit à la main : un courriel, une conversation de messagerie ou le texte d'une brochure. Il contient des emplacements (`{sollicite}`, `{partenaire}`, `{montant}`…) et des formulations au choix (`[[a|b|c]]`).
- **Les variantes** sont produites par le code (`python -m investment_offer_check.documents`), qui remplit les emplacements à partir de listes écrites à la main (`evaluation/listes.toml`) et d'un registre fictif (`evaluation/registre_fictif.toml`), avec un tirage reproductible. Elles ne sont jamais produites par le modèle de langage évalué.
- **Chaque modèle reprend un schéma décrit par l'AMF** (Autorité des marchés financiers) : faux livret, faux conseiller en crypto-actifs, courriel de bilan avec frais de retrait, placement en biens divers, conversion chez un prestataire autorisé puis orientation vers une plateforme, usurpation d'un acteur autorisé, récupération de fonds au nom d'un régulateur.
- **Aucun acteur réel** n'apparaît, hormis les régulateurs, qui sont des autorités publiques : les noms fictifs portent « fictif », « fictive » ou « exemple », et un test vérifie qu'aucune marque de la liste des acteurs officiels n'apparaît dans un document.
- **Le marquage** « DOCUMENT FABRIQUÉ POUR TEST » ouvre chaque document ; il est retiré avant l'analyse, pour que le modèle ne le voie pas.

## Deux jeux de modèles

| Jeu | Écriture | Usage | Taille |
|---|---|---|---|
| Mise au point | écrits pendant la conception de l'outil, et vus pendant tout le réglage | réglage de l'extraction et des vérifications | 10 modèles, 14 variantes chacun : 140 documents (7 modèles et 98 documents jusqu'au 3 décembre 2026, voir le cadrage) |
| Modèles réservés | écrits à la main avant tout réglage, jamais montrés pendant le réglage | mesure finale seulement | 8 à 10 modèles, au moins 10 variantes chacun : au moins 100 documents |

Les modèles réservés sont écrits avant le réglage, gardés hors du dépôt jusqu'à la mesure finale, et leur empreinte (une signature du contenu qui change si un seul caractère change) est publiée dès qu'ils sont terminés, comme pour les domaines exclus du test. Ils ne reprennent pas les formulations de la mise au point. Correction du 8 décembre 2026 : les consignes du modèle ont été réglées sur la mise au point du 3 au 6 décembre 2026, avant l'écriture des modèles réservés, qui n'ont été montrés à aucune étape de ce réglage ; « écrits avant le réglage » ne vaut donc pas pour ce réglage des consignes.

Ils contiennent aussi les pièges les plus durs (ajout du 3 décembre 2026, avant leur écriture, parce que l'essai sur la mise au point laisse penser que ses documents sont faciles) : plusieurs domaines dans un même document, un établissement autorisé cité plus souvent que l'entité qui sollicite, et une entité qui sollicite sans aucun domaine (seulement un nom ou un numéro de téléphone).

Auteurs des modèles réservés (ajout du 8 décembre 2026, avant l'écriture des modèles réservés et avant toute mesure sur eux) : huit modèles sont écrits par l'auteur du projet ; deux modèles sont écrits par des personnes extérieures au projet, qui n'ont jamais vu l'outil, puis mis au format par l'auteur, sans changer leur contenu. L'empreinte des deux modèles extérieurs est publiée avec celle des autres ; ils peuvent être terminés après les huit autres, mais avant le gel de l'outil (10 janvier 2027). Raison : des modèles écrits par des personnes qui ne connaissent ni l'outil ni la mise au point donnent une mesure plus indépendante.

## Ce qui est annoté pour chaque document

- **L'entité qui sollicite** : celle qui reçoit l'argent ou se présente comme le prestataire du placement, avec l'ensemble de ses domaines cités (vide si le document n'en cite aucun) et ses noms acceptés, le sien et ceux des entités de son groupe. Les règles de correction sont dans le cadrage (section 8, « Correction de l'extraction »).
- **Les autres entités et leur rôle** : `cité comme partenaire` (un établissement autorisé, banque ou assureur, présenté comme dépositaire ou garant), `régulateur cité` (l'AMF présentée comme garante ou mandante), `autre`.
- **Les pièges** du modèle, notés pour mesurer les erreurs par type de piège : établissement présenté comme partenaire, numéro d'agrément emprunté ou inventé, régulateur cité, nom de l'acteur imité repris tel quel, domaine proche d'un domaine officiel, prestataire autorisé réellement utilisé pour le premier virement.
- **Le clone** : pour une usurpation, l'acteur autorisé imité.

L'annotation est écrite dans le modèle (section `[attendu]`) et reportée par le code sur chaque variante : elle ne dépend d'aucune sortie de l'outil.
