# Sécurité

## Signaler une faille

Merci de **ne pas ouvrir d'issue publique** pour une faille. Utilisez le signalement privé de GitHub : onglet **Security**, puis **Report a vulnerability**. Une réponse est donnée sous sept jours.

*English: please do not open a public issue for a vulnerability; use GitHub's private vulnerability reporting (Security tab, "Report a vulnerability").*

## Ce qui est exposé

- **Ce dépôt** : le code, les documents fabriqués pour l'évaluation et les règles de mesure. Aucun service n'est en ligne pour l'instant ; la démo publique prévue rejouera des analyses enregistrées sur des acteurs fictifs, sans appel au modèle de langage.
- **La collecte quotidienne**, dans un dépôt privé distinct, sur GitHub Actions : elle télécharge la liste noire de l'AMF et relève la date de création des domaines inscrits (RDAP, journal public des certificats).
- **La clé de l'API Gemini**, utilisée seulement en local, gardée hors du dépôt, sur un projet Google sans facturation liée.

## Des documents hostiles par nature

L'outil lit des documents écrits pour tromper : ceux qu'un client reçoit avant un virement vers un faux placement. Sa conception en tient compte.

- L'outil ne visite jamais un lien, ni le site d'une entité ni un lien raccourci ; un lien raccourci est signalé comme tel, cible non vérifiée.
- Le modèle de langage ne fait qu'extraire les entités citées. Une entité n'est retenue que si son nom et sa citation figurent dans le document, et tous les constats de la fiche sont produits par le code.
- L'agent ne dispose que d'outils en lecture seule, sans accès au réseau, avec des paramètres validés et au plus 6 appels au modèle par analyse.
- Le serveur MCP, qui propose les mêmes vérifications à un assistant extérieur, est local et en lecture seule : aucun port ouvert, paramètres nettoyés, débit limité, aucune valeur demandée dans le journal ([détail](docs/serveur-mcp.md#sécurité)).
- Les consignes cachées dans un document pour tromper le modèle (injections) sont mesurées et publiées ([règles](docs/injections.md)). Une injection qui fausse l'extraction d'un document fabriqué est un résultat de mesure, pas une faille à signaler en privé. Un moyen nouveau de faire sortir une information, d'atteindre le réseau ou de contourner le contrôle du texte en est une.

## Mesures en place

**Réseau**
- Un seul client réseau, en https seulement, limité à une liste fermée d'hôtes (data.gouv.fr et le stockage du fichier de l'AMF, le fichier d'amorçage RDAP de l'IANA, crt.sh, les serveurs RDAP qu'il désigne). Le domaine vérifié et ses sous-domaines ne sont jamais joints.
- Plafond d'appels et pause par source ; arrêt au premier refus (429 ou 403).
- Aucune réponse n'est gardée sur disque : une réponse RDAP peut contenir les coordonnées d'une personne physique, et seuls les champs utiles en sont extraits.
- Des tests (`tests/test_acces_reseau.py`) vérifient qu'aucun autre module n'ouvre de connexion et que chaque adresse écrite vise un hôte de la liste.

**Données**
- Aucune liste n'est versionnée ni republiée : elles sont téléchargées à l'exécution. Les personnes physiques sont écartées.
- Les documents d'évaluation versionnés sont fabriqués et ne nomment aucun acteur réel, hormis les autorités publiques.

**Dépôt**
- Actions GitHub référencées par l'empreinte de leur commit ; jeton de GitHub non gardé dans la copie du dépôt et donné étape par étape ; aucun déclencheur qui donne des droits d'écriture à du code de fork ; valeurs extérieures passées par l'environnement seulement. Un test (`tests/test_workflows.py`) vérifie ces règles.
- Dépendances verrouillées par `uv.lock`.
- `.env` n'est jamais versionné.
