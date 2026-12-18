# Règles d'annotation des usurpations

Ces règles sont commitées avant toute annotation et avant toute mesure. Elles ne changent plus une fois l'annotation commencée ; une correction passe par un nouveau commit qui en donne la raison et la date.

## Modifications

- 2 décembre 2026, avant toute mesure : l'objectif de la mise au point passe à 50 domaines identifiés, au lieu de 100 ; la règle de lenteur (passage à 80) ne s'applique plus. L'objectif du test reste de 50 domaines identifiés. Les 20 premiers domaines n'ont pas été chronométrés : l'annotateur estime de 3 à 4 minutes par domaine, chiffre présenté comme une estimation.
- 14 décembre 2026 : deux phrases de ce document et la commande de suivi gardaient les anciens objectifs (100 et 80) ; elles sont alignées sur la modification du 2 décembre 2026 (50).
- 14 décembre 2026, écart à la règle : des réponses de l'outil sur des domaines de mise au point pas encore annotés ont été vues par l'annotateur, pendant l'étude des marques des listes de l'AMF. Elles portent sur les domaines qui imitent deux acteurs et sur quatre exemples isolés. Un seul de ces domaines, au rang 27, figure parmi les 100 premiers du tirage ; il est annoté comme les autres, et tout domaine de cette liste atteint par l'annotation est compté à part dans les résultats. Aucun domaine du test n'est concerné, et la mise au point ne juge aucun seuil. Plus aucun résultat par domaine n'est consulté avant la fin de l'annotation. Complément du 18 décembre 2026, avant la fin de l'annotation : la liste a été reconstituée à partir des messages et des commandes de cette journée, sans être montrée à l'annotateur. Elle contient les domaines de rang supérieur à 20 alors cités, et tous ceux du tirage qui contiennent la marque des deux acteurs, soit 19 domaines, dont le seul rang 27 parmi les 100 premiers. Elle reste en local, comme la liste noire dont elle est tirée ; son empreinte SHA-256 est `c648e0d3068f59b8e2257b7aa9955c4a62dae3cdebbbf38a3986259120e92e21`. Le bilan (`python -m investment_offer_check.usurpations … --deja-vus FICHIER`) publie leur nombre parmi les domaines identifiés, puis tous les résultats sans eux ; le choix de l'écart de la référence 3 se fait sur tous les domaines, comme le prévoit le cadrage.
- 2 décembre 2026 : la version 2 du filtre de la liste écarte le domaine d'anonymisation « prénomnom.com » (rang 16 du tirage de la mise au point), qui n'est pas un vrai domaine. Le tirage de la mise au point a été fait avec la version 1 (1 075 domaines) et reste celui-ci : le rang 16 est annoté `aucun identifiable`. Le nombre de domaines de la période du test ne change pas (130).

## À quoi sert l'annotation

Une usurpation est une inscription de la liste noire de l'AMF (Autorité des marchés financiers) dont le site ou l'adresse de courriel imite un acteur autorisé : une banque, un assureur, une société de gestion, un prestataire sur crypto-actifs. La liste dit qu'il y a usurpation, mais pas quel acteur est imité.

L'annotation ajoute cette information à la main, pour environ 150 domaines. Elle sert à mesurer si l'outil reconnaît un clone avant que l'AMF l'inscrive (cadrage, section 8) : pour chaque domaine annoté, on regarde si l'outil le signale comme proche d'un acteur autorisé, en utilisant la liste telle qu'elle était la veille de l'inscription.

## Ce qui est annoté

- **L'unité est un domaine** : le domaine enregistrable (le nom acheté auprès d'un bureau d'enregistrement, par exemple `banque-fictive-invest.com`), tel que la collecte le calcule. Un domaine présent comme site et comme adresse de courriel n'est annoté qu'une fois, à sa première date d'inscription.
- **La première inscription décide du jeu.** Un domaine inscrit une première fois avant 2026 appartient à la mise au point et n'entre jamais dans le test, même s'il est inscrit de nouveau en 2026.
- **Seule la catégorie « Usurpation » de la liste est retenue.** La catégorie « Usurpation_AMF » (de faux agents de l'AMF elle-même) relève d'un autre piège, le faux régulateur, traité dans les modèles de documents ; les inscriptions classées dans les deux catégories à la fois sont écartées.
- **Sont écartés** : les adresses chez une messagerie publique (gmail.com, outlook.fr…), les pages sur une plateforme ou un hébergeur partagés, et les 20 domaines retirés du test (`docs/exclusions-test.md`).
- **Domaines disponibles** au 27 novembre 2026 : 1 075 en mise au point (inscrits jusqu'au 31 décembre 2025) et 130 dans la période du test rétrospectif (1er janvier au 27 novembre 2026).

## Tirage séquentiel

- Une graine fixée (le nombre qui rend un tirage au hasard reproductible) range les domaines de chaque jeu dans un ordre aléatoire : 20261203 pour la mise au point, 20261204 pour le test.
- On annote dans cet ordre, sans en sauter aucun, jusqu'à avoir **50 domaines dont l'acteur est identifié** (certitude `certaine` ou `probable`) en mise au point, et **50 dans le test** ; ou jusqu'à épuisement des domaines disponibles. Les domaines `aucun identifiable` ou `incertaine` rencontrés en chemin restent annotés et sont rapportés à part.
- Le tirage est fait par un script versionné, qui n'écrit que la liste ordonnée des domaines, dans un fichier local jamais publié.
- L'objectif de 50 domaines identifiés n'est réduit pour aucun des deux jeux.

## Ce que l'annotateur peut consulter

- Le nom du domaine lui-même, sa catégorie et sa date d'inscription.
- Les registres publics des acteurs autorisés : REGAFI (la liste officielle des établissements financiers autorisés en France), les listes blanches de l'AMF, les sites officiels des acteurs.
- Un moteur de recherche, sur le nom de l'acteur supposé, jamais sur le domaine inscrit.

La commande `python -m investment_offer_check.annotation chercher "NOM DE L'ACTEUR"` retrouve le nom exact et les références d'un acteur dans REGAFI et les listes de l'AMF, sans appel réseau (ajout du 14 décembre 2026). Elle part du nom que l'annotateur a déjà identifié et refuse un nom de domaine. Elle ne lit ni la liste noire, ni les règles de ressemblance de l'outil.

Il ne consulte jamais :

- **le site inscrit lui-même**, ni aucun lien qui y mène : la règle de sécurité du projet interdit de visiter un lien suspect, et l'annotateur la suit aussi ;
- une sortie de l'outil ou d'une référence simple, pour aucun domaine, avant la fin de l'annotation du jeu concerné. Pour le test, cette règle tient jusqu'à la mesure finale.

## Quand le test est annoté

Annoter le test tôt ferait courir un risque : en cherchant l'acteur imité, l'annotateur pourrait enrichir la liste des domaines officiels ou les règles de ressemblance de l'outil avec ce qu'il vient de voir. Le test est donc annoté **après le gel de l'outil**, juste avant la mesure finale :

1. Un commit daté gèle l'outil : la liste des domaines officiels des acteurs souvent imités, les seuils et règles de ressemblance, la normalisation des noms.
2. Le test est annoté ensuite, selon ces règles.
3. Un acteur du test absent de la liste gelée reste un échec de l'outil ; il n'est jamais ajouté à la liste pour la mesure finale. Il peut l'être après, pour la v2, et le rapport le dit.

## Ce qui est noté pour chaque domaine

| Champ | Contenu |
|---|---|
| `acteur_imite` | Nom de l'acteur autorisé imité, tel qu'il apparaît dans son registre ; ou `aucun identifiable` |
| `reference_acteur` | Identifiant dans le registre consulté (REGAFI, liste blanche de l'AMF) ou domaine officiel de l'acteur ; vide si aucun. Plusieurs références du même acteur sont séparées par « + » |
| `type_acteur` | `banque`, `assureur`, `société de gestion`, `prestataire crypto-actifs`, `autre acteur financier`, `étranger hors registre français` |
| `indice` | Ce qui révèle l'imitation, une valeur parmi celles de la liste ci-dessous |
| `certitude` | `certaine`, `probable` ou `incertaine` |
| `secondes` | Temps passé sur ce domaine, pour les 10 premiers de chaque jeu |
| `remarque` | Texte libre court, sans nom de personne |

Valeurs de `indice` :

- `marque exacte` : le nom de l'acteur apparaît tel quel, avec ou sans mot ajouté (`banque-fictive-france.com`) ;
- `marque modifiée` : une lettre changée, ajoutée ou retirée (`banqe-fictive.com`) ;
- `caractère trompeur` : un caractère d'une autre écriture ou un chiffre qui ressemble à une lettre (`banque-f1ctive.com`) ;
- `sigle ou abréviation` : le sigle de l'acteur (`bfi-placements.com` pour « Banque Fictive Internationale ») ;
- `autre extension` : le nom officiel avec une autre fin de domaine (`.net` au lieu de `.fr`) ;
- `aucun indice dans le nom` : l'acteur n'est identifiable que par le registre ou la recherche ;
- `aucun acteur identifiable`.

## Cas difficiles

- **Plusieurs acteurs possibles** : noter le plus précis (l'entité plutôt que le groupe) ; si deux restent également possibles, noter les deux, séparés par « ou », avec la certitude `incertaine`.
- **Mot courant** : un domaine fait de mots courants du métier (« capital », « patrimoine », « invest ») n'imite pas un acteur qui porte un de ces mots, sauf si la combinaison est propre à cet acteur.
- **Acteur étranger** : s'il figure dans REGAFI au titre de la libre prestation de services ou d'une succursale, il est annoté comme les autres ; sinon, `étranger hors registre français`.
- **Acteur disparu ou renommé** : noter son dernier nom au registre et le signaler en remarque.
- **Nom de personne dans le domaine** : aucune annotation sur la personne ; `acteur_imite` reçoit `aucun identifiable` si aucun acteur autorisé n'apparaît par ailleurs, et la remarque dit seulement « nom de personne ».

## Comment l'annotation est utilisée

- **Dénominateur** : le rappel (la part des domaines que l'outil signale) se calcule sur les domaines dont l'acteur est identifié, avec la certitude `certaine` ou `probable`. Les domaines `aucun identifiable` ou `incertaine` sont rapportés à part, avec ce que l'outil en dit.
- **Bon acteur** : un signalement ne compte comme correct que s'il nomme l'acteur annoté ou l'un de ses domaines officiels. Pour une annotation « A ou B », un signalement qui nomme A ou B est correct. Un signalement qui nomme un autre acteur compte comme manqué, et ces cas sont rapportés à part.
- **Même règle pour les références simples** (correspondance exacte, correspondance approximative) : elles sont jugées exactement comme l'outil.
- Les résultats sont donnés par valeur d'`indice` et par niveau de certitude.

## Temps d'annotation et cohérence

- Les 10 premiers domaines de chaque jeu sont chronométrés. Ce temps est publié ; il ne change pas l'objectif.
- Un seul annotateur fait tout le travail ; son accord avec lui-même est mesuré : 15 domaines de la mise au point, tirés au hasard, sont annotés une seconde fois au moins une semaine plus tard, sans revoir la première annotation. La part d'`acteur_imite` identiques est publiée avec son intervalle de confiance à 95 % ; sur 15 domaines, ce n'est qu'une indication.

## Conservation et scellés

- Les annotations portent sur des lignes réelles de la liste : elles ne sont jamais publiées dans ce dépôt. Elles sont gardées dans le dépôt privé de la collecte.
- Dès que l'annotation du test est terminée, l'empreinte SHA-256 de son fichier (une signature du contenu qui change si un seul caractère change) est publiée dans ce dépôt, comme pour les domaines exclus. On peut ainsi vérifier plus tard qu'elle n'a pas été retouchée après coup.
- Ordre : ces règles, puis le script de tirage, puis l'annotation de la mise au point, puis le gel de l'outil, puis l'annotation du test, puis la publication de son empreinte, puis la mesure finale. Aucune mesure sur le test avant.
