# Assistant Text-to-SQL — phase 5

## Architecture et flux

`llm_engine.py` expose une interface minimale (`LanguageModel`) et un adaptateur Groq. Le fournisseur, le modèle et le timeout viennent de l'environnement ou du fichier local `.env` chargé avec python-dotenv. Le client n'est créé qu'à la demande ; une clé absente produit un message explicite. Les exceptions réseau, timeout, authentification et quota sont traduites en messages génériques sans inclure l'objet d'exception ni la clé.

`prompt_builder.py` prend le schéma DuckDB actif, les types physiques, les types probables fournis par le détecteur, les descriptions provisoires vérifiées dans le dictionnaire et au plus trois valeurs courtes par colonne non identifiante. Il n'envoie ni le DataFrame complet ni des exemples de colonnes d'identifiants. La question et les valeurs d'exemple sont explicitement présentées au modèle comme des données non fiables.

`text_to_sql.py` orchestre obligatoirement : question → contexte limité au schéma → modèle → parsing strict JSON → validation SQL existante → exécution existante → résultats. Une sortie hors périmètre ou qui demande une précision ne contient pas de SQL exécutable. Un SQL présent dans une sortie `ready` n'est jamais transmis directement à DuckDB : il doit être accepté par `SQLValidator`, puis `QueryExecutor` le revalide encore.

La page Streamlit `4_AI_Assistant.py` affiche le SQL validé et le DataFrame de résultats. Elle indique comment configurer `.env` si aucune clé n'est disponible.

## Réponse structurée

Le parseur exige exactement les clés `status`, `sql`, `explanation`, `chart_type`, `clarification_question`, contrôle leurs types et refuse SQL en statut autre que `ready`. Les statuts acceptés sont `ready`, `clarification_needed`, `out_of_scope` et `rejected_request`. Un SQL invalide, une colonne/table inconnue ou une commande d'écriture aboutit à `validation_rejected` sans exécution.

Le prompt demande le mode JSON Groq. La documentation Groq précise que ce mode garantit une syntaxe JSON, pas le respect complet du schéma applicatif ; la validation locale demeure donc indispensable. [Référence Groq — sorties structurées](https://console.groq.com/docs/structured-outputs).

## Configuration

Copier `.env.example` vers `.env`, puis renseigner localement `GROQ_API_KEY`. `.env` est ignoré par Git. Les tests ne nécessitent pas de clé : ils emploient un faux fournisseur déterministe. L'adaptateur Ollama pourra implémenter le même protocole `LanguageModel`; il n'est pas encore inclus.

Le modèle par défaut documenté est `openai/gpt-oss-20b`, configurable via `GROQ_MODEL`. Les identifiants modèles et leur disponibilité peuvent évoluer ; vérifier la documentation Groq lors du déploiement. [Fiche officielle GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b).

## Référence Pandas et portée des résultats

Les tests d'intégration utilisent le CSV réel et comparent huit cas au calcul Pandas indépendant : total, moyenne/médiane, bénéficiaire en tête, classement, distribution des modalités, fréquence des objets, valeurs manquantes de RNA et bénéficiaires distincts. Ces cas testent le pipeline avec des réponses SQL déterministes simulant le fournisseur. Ils vérifient le contrat et les calculs, mais ne mesurent pas la qualité d'un modèle Groq en direct. Une telle mesure exige une clé, des appels réels et une évaluation répétée des sorties du modèle.

Le modèle peut produire une requête sémantiquement discutable même si elle est syntaxiquement valide. La validation SQL garantit surtout la conformité à la politique de lecture et au schéma, pas la bonne interprétation métier. Les descriptions des colonnes du fichier de subventions sont provisoires ; les dates, pourcentages et identifiants suspects ne doivent pas être interprétés sans validation métier.
