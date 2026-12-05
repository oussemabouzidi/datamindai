# Exécution SQL contrôlée

## Parcours d'une requête

Le DataFrame importé est copié dans une base DuckDB en mémoire sous le nom fixe `dataset`. Un nouvel import remplace cette table dans une transaction ; le DataFrame fourni au gestionnaire n'est pas modifié. Le schéma exposé provient de `information_schema.columns`.

Une requête doit passer par `SQLValidator.validate`, qui utilise l'arbre syntaxique DuckDB de SQLGlot. Le validateur n'accepte qu'un seul nœud racine `SELECT` (un `WITH ... SELECT` est représenté comme un `SELECT`). Il rejette les instructions non analysées et les références à d'autres tables, catalogues ou schémas. Les CTE sont permises, mais ne peuvent masquer `dataset`. SQLGlot résout ensuite les colonnes et rejette les noms inconnus ou ambigus.

Les fonctions sont soumises à une liste d'autorisation explicite orientée analyse. Cela bloque notamment les fonctions aléatoires, les fonctions de séquence et les fonctions de lecture de fichiers. DuckDB est configuré avec `enable_external_access=False` en défense complémentaire.

Le résultat de validation est lié à l'empreinte du schéma courant. `QueryExecutor` revalide le SQL immédiatement avant exécution et refuse un jeton d'un autre validateur ou d'un schéma devenu obsolète. Il encapsule la requête dans un `SELECT` limité à `max_rows + 1`, retourne au plus `max_rows` et signale si le résultat est tronqué. La limite de temps utilise `threading.Timer` et `Connection.interrupt()`. Les erreurs destinées à l'interface ne révèlent pas les chemins ou détails internes de DuckDB.

## Règles et limites

- Aucune commande autre que `SELECT` / `WITH ... SELECT`, aucun multi-statement, aucune table externe et aucune fonction hors liste ne sont exécutés.
- Le schéma et les noms de colonnes sont vérifiés au moment de la validation et encore avant exécution.
- La limite de lignes borne le résultat transféré, mais n'empêche pas nécessairement DuckDB de parcourir ou agréger une grande table en amont.
- Le timeout par interruption est une mesure pratique ; son comportement dépend de l'opération et de la version de DuckDB. Il ne remplace pas une isolation de processus pour des requêtes hostiles à fort coût.
- La politique d'autorisation est volontairement restrictive : une fonction analytique légitime non listée sera refusée jusqu'à revue et ajout explicite.
- SQLGlot analyse le dialecte DuckDB, mais aucun validateur applicatif ne constitue une preuve générale d'absence de vulnérabilité. Garder DuckDB et SQLGlot à jour et étendre la suite de tests à chaque changement de politique.
- Les colonnes CSV sont conservées sous forme textuelle par l'ingestion pour préserver les identifiants et les chaînes source. Les requêtes numériques doivent donc convertir explicitement et prudemment, par exemple avec `TRY_CAST(montant AS DOUBLE)`. Le moteur ne devine ni n'altère les types des données.
- La base et ses données sont uniquement en mémoire et vivent avec le gestionnaire de session ; elles ne sont pas persistées sur disque par ce module.

## Validation testée

Les tests couvrent les agrégations sur le véritable CSV, les filtres, tris, CTE, colonnes inconnues/ambiguës, remplacements de dataset, résultats vides, limite de lignes, timeout, SQL mal formé, multi-statements, commandes d'écriture/administration et fonctions/sources externes refusées.
