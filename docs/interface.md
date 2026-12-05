# Interface Streamlit et intégration — phase 8

## Navigation

Le routeur `app.py` organise cinq pages : Accueil / Import, Dashboard, Data Profiling, Data Cleaning et AI Assistant. Le thème partagé reste sobre, responsive et centré sur les tableaux, KPI et graphiques. Les pages ne redéfinissent pas les calculs du profilage, du nettoyage, du SQL, des graphiques ou de la synthèse : elles appellent les modules `src/`.

## Données et état de session

Les DataFrames brut et actif, l'instance de nettoyage, le gestionnaire DuckDB, les métadonnées et l'historique de conversation restent dans la session Streamlit. Un import de remplacement est confirmé explicitement et n'installe le nouveau dataset qu'après réussite de l'ingestion et de son enregistrement en mémoire. Il remplace ensuite la connexion précédente et vide le contexte lié à l'ancien fichier.

Les transformations de nettoyage ne deviennent actives qu'après confirmation. À ce moment, `sync_cleaning_revision` publie la version transformée dans DuckDB, met à jour le DataFrame actif et réinitialise l'historique IA. La copie brute reste restaurable dans `CleaningSession`. L'historique de conversation est plafonné et effaçable ; le bouton de navigation permet de fermer et vider la session.

Le Dashboard compose les fonctions existantes de schéma, profilage, DuckDB, validation SQL, exécution et visualisation. Les filtres s'appliquent à une copie de travail et recalculent les indicateurs sans muter le dataset actif.

## Parcours vérifié

Le test Streamlit utilise le CSV réel pour l'import puis navigue vers le profilage, le Dashboard et le nettoyage. Un essai conversationnel réel avec Groq suit le chemin question → SQL validé → exécution → résultat → graphique → synthèse vérifiée. Les données demeurent en mémoire et ne sont pas écrites dans `data/`.
