# Synthèse intelligente des résultats — phase 7

## Flux et contexte transmis

`result_summarizer.py` reçoit le texte de la question, le SQL validé/exécuté, le statut d'exécution, le DataFrame de résultat et des métadonnées/limites explicitement fournies par l'application. Il ne reçoit ni la table DuckDB, ni le DataFrame source, ni les autres lignes du dataset. Le contexte est limité à 20 lignes, 12 colonnes et 160 caractères par cellule ; il indique aussi si le tableau SQL était tronqué et si l'extrait de synthèse est incomplet. Les contenus du résultat et de la question restent des données non fiables.

L'adaptateur `LanguageModel` et Groq existants sont réutilisés. La sortie doit être un JSON avec réponse directe, constats, interprétation, limites et question complémentaire.

## Vérification des affirmations

Les nombres présents dans les colonnes réellement numériques du DataFrame résultat et dans les métadonnées transmises forment la liste de valeurs vérifiables. Les nombres détectés dans chaque phrase de sortie sont normalisés (séparateurs décimaux/français) puis comparés à cette liste avec une tolérance liée à la précision affichée : un montant de type `2117632.3200000003` peut ainsi être présenté `2 117 632,32`, mais une valeur sans rapport est refusée. Une réponse ou interprétation contenant un nombre non vérifié est remplacée ; un constat non vérifié est supprimé. Les affirmations causales sont écartées ou remplacées par une formulation descriptive. Les limites fournies par l'application sont ajoutées à la réponse.

Cette vérification contrôle les chiffres, pas l'intégralité de la sémantique. Une synthèse non numérique peut toujours mal reformuler une catégorie ; le SQL et le tableau restent donc visibles et constituent la référence vérifiable.

## Cas sans synthèse LLM

- Résultat SQL vide : message explicite et proposition de modifier le filtre ; aucun appel modèle.
- Exécution en échec : aucune conclusion, aucun appel modèle.
- Résultat marqué insuffisant/ambigu : demande de précision locale, aucun appel modèle.
- Fournisseur indisponible : erreur compréhensible, tableau SQL conservé dans l'interface.

Les limites de généralisation et les colonnes entièrement vides sont calculées par l'application à partir du dataset actif et ajoutées à la synthèse. Pour le fichier Manosque, l'application formule explicitement le périmètre observé et le nombre de lignes calculé à l'import ; ces données ne sont pas généralisées aux associations françaises.

## Tests et limites

Les tests utilisent des résultats calculés par DuckDB sur le CSV fourni (montant total et bénéficiaire classé en tête), une réponse fournisseur simulée, des affirmations chiffrées fausses, une formulation causale, un résultat vide, des états failed/insufficient et un JSON invalide. Sans clé configurée, ils n'émettent aucun appel Groq. Les tests prouvent l'application des garde-fous, pas que chaque réponse libre du modèle est sémantiquement parfaite.
