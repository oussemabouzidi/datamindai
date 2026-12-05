# Visualisation automatique — phase 6

## Source et sélection

`generate_chart` reçoit uniquement le DataFrame de résultats produit par `QueryExecutor`. Il ne consulte pas le DataFrame source ni les valeurs du dataset actif. Les types sont déterminés à partir des types physiques Pandas et des valeurs : numérique, date/heure native, catégorie, ou colonne vide. Une chaîne qui ressemble à une date reste une catégorie ; le nom de la colonne n'est jamais utilisé pour lui attribuer un type date.

Règles automatiques :

- date native + une mesure numérique sans catégorie : courbe, dates triées ;
- une catégorie + une mesure : barres, ou secteurs si les catégories sont au nombre de cinq au plus, les mesures non négatives et leur somme positive ;
- deux mesures numériques sans catégorie/date : nuage de points ;
- une seule mesure numérique : histogramme ;
- résultats vides, complexes, ambigus ou non compatibles : tableau seul.

Le type fourni par le modèle peut être préféré uniquement s'il est compatible avec le DataFrame. L'utilisateur peut choisir Automatique, Aucun graphique ou un type précis. Un remplacement incompatible donne le tableau et une explication au lieu de forcer une visualisation trompeuse.

Le générateur ne regroupe pas les lignes : il représente les valeurs exactes retournées par SQL. Si plusieurs lignes ont la même catégorie ou la même date pour les axes d'un bar/pie ou d'une courbe, le graphique est refusé plutôt que d'inventer une agrégation. Les valeurs nulles requises par les axes sont omises du graphique et comptées dans l'explication ; le DataFrame tabulaire n'est pas modifié.

Au-delà de vingt catégories, le graphique en barres montre les vingt valeurs les plus élevées et indique le nombre omis. Le tableau SQL garde toutes ses lignes. Titres et axes nomment les colonnes/mesures, les unités facultatives peuvent être fournies par l'appelant, et l'explication rappelle que la série affichée provient du résultat SQL sans recalcul.

## Tests

La suite couvre barres, secteurs, courbes, nuage de points, histogrammes, remplacement de type, dates natives face aux dates textuelles, résultats vides/nuls/complexes, valeurs négatives, catégories répétées et nombreuses, ainsi que l'identité entre les points du graphique et un résultat réel de `QueryExecutor`.
