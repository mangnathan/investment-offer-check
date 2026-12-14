# Serveur MCP local

MCP (Model Context Protocol) est un protocole standard qui donne des outils à un assistant, c'est-à-dire à un programme qui dialogue avec un modèle de langage. Ce serveur met les vérifications du projet à la disposition d'un tel assistant. Un analyste peut alors demander « que sait-on de ce site ? » et recevoir des constats datés et sourcés.

Le serveur n'ajoute aucune détection : il donne un autre accès au même code. Il n'appelle aucun modèle de langage.

## Les trois outils

| Outil | Paramètre | Réponse |
|---|---|---|
| `verifier_domaine` | un domaine ou une adresse de site, 253 caractères au plus | inscription sur la liste noire de l'AMF (l'Autorité des marchés financiers), domaine officiel d'un acteur autorisé ou ressemblance avec l'un d'eux, date de création |
| `chercher_nom` | un nom d'entité, 200 caractères au plus | correspondance avec la liste noire ou avec un acteur autorisé |
| `verifier_agrement` | un numéro d'agrément, 40 caractères au plus | l'acteur autorisé qui porte ce numéro, s'il y en a un |

Exemple : `verifier_domaine` avec `rivoli-gestlon-exemple.fr`, un site fictif, répond :

```text
- rivoli-gestlon-exemple.fr est inscrit sur la liste noire de l'AMF depuis le 30/05/2026 [source : liste noire fictive du 01/06/2026]
- rivoli-gestlon-exemple.fr diffère de 1 caractère(s) du domaine officiel de Rivoli Gestion Exemple (rivoli-gestion-exemple.fr) [source : registre fictif]
- rivoli-gestlon-exemple.fr a été créé le 18/05/2026, 14 jours avant l'analyse [source : relevé fictif]
```

L'absence de constat ne veut pas dire que l'entité est fiable, et le nom d'un acteur autorisé est souvent usurpé. Le serveur le rappelle à l'assistant quand celui-ci se connecte. La décision revient à l'analyste.

## Brancher un assistant

1. Installer le projet comme dans le [démarrage rapide](../README.md#démarrage-rapide).
2. Déclarer le serveur dans le fichier de configuration de l'assistant. Beaucoup d'assistants compatibles utilisent cette forme ; remplacer `CHEMIN/investment-offer-check` par le dossier complet du dépôt :

   ```json
   {
     "mcpServers": {
       "investment-offer-check": {
         "command": "uv",
         "args": [
           "run", "--quiet", "--directory", "CHEMIN/investment-offer-check",
           "python", "-m", "investment_offer_check.serveur_mcp"
         ]
       }
     }
   }
   ```

3. Relancer l'assistant : il démarre le serveur lui-même. Lancée à la main dans un terminal, la commande semble ne rien faire : elle attend les messages d'un assistant.

Par défaut, les listes sont fictives. Les listes réelles se chargent avec `--sources collecte`, `--instantane` et `--date-analyse`, à partir de fichiers déjà téléchargés. Les constats sur de vrais acteurs partent alors chez l'assistant, et souvent chez le fournisseur de son modèle : cet usage doit rester local, et les constats ne doivent pas être republiés.

## Sécurité

La norme MCP (version du 28 juillet 2026) demande à un serveur de [valider les paramètres, limiter le débit et nettoyer ses réponses](https://modelcontextprotocol.io/specification/2026-07-28/server/tools).

- **Local seulement.** L'assistant et le serveur dialoguent par l'entrée et la sortie standard du programme, sans port ouvert. C'est le mode recommandé pour un serveur local par les [bonnes pratiques de sécurité de MCP](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices).
- **Lecture seule.** Les outils cherchent dans des listes déjà chargées. Ils ne joignent pas le réseau, ne visitent aucun lien et n'écrivent aucun fichier.
- **Paramètres contrôlés.** Un paramètre vide ou trop long est refusé avec un message clair. Les réponses répètent la valeur demandée : elle est donc ramenée à une seule ligne, sans caractère invisible, pour qu'un texte piégé ne puisse pas y écrire un faux constat.
- **Débit limité** à 60 appels par minute.
- **Journal discret.** Il donne l'outil appelé, la durée et les refus, jamais la valeur demandée ni la réponse. Il est écrit sur la sortie d'erreur ; beaucoup d'assistants le gardent dans leurs propres journaux.
- **Aucune personne physique** dans les listes chargées : elles sont écartées à la lecture.

Limite : le serveur ne contrôle pas ce que l'assistant fait des constats. Un modèle peut les résumer de travers ou se laisser tromper par un document piégé ; seule la réponse du serveur, avec sa source, fait foi.

## Lien avec l'agent du projet

Le serveur reprend le code des outils de l'agent, sauf celui qui rend l'analyse finale. L'agent mesuré dans [mesures-mise-au-point.md](mesures-mise-au-point.md) ne passe pas par ce serveur : il appelle les vérifications directement, et ses mesures n'en dépendent pas.
