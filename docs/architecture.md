# Architecture proposée — DataMind AI

## Principes

- Application conversationnelle d’analyse, sans prétendre à un agent autonome.
- Données brutes préservées ; aucune correction silencieuse.
- Identifiants lus comme texte et jamais convertis en flottant.
- Les statistiques sont calculées par Python/Pandas/DuckDB. Le LLM n’explique que des résultats réellement produits.
- SQL généré non fiable jusqu’à validation syntaxique et politique avant exécution.
- Session locale en mémoire par défaut ; ne pas persister les fichiers importés sans choix explicite.

## Structure proposée

```text
DataMind-AI/
├── app.py
├── pages/
│   ├── 1_Dashboard.py
│   ├── 2_Data_Profiling.py
│   ├── 3_Data_Cleaning.py
│   └── 4_AI_Assistant.py
├── src/
│   ├── ingestion/
│   │   ├── file_loader.py
│   │   └── schema_detector.py
│   ├── profiling/
│   │   ├── profiler.py
│   │   └── anomaly_detector.py
│   ├── cleaning/
│   │   └── cleaner.py
│   ├── database/
│   │   ├── duckdb_manager.py
│   │   ├── sql_validator.py
│   │   └── query_executor.py
│   ├── ai/
│   │   ├── llm_engine.py
│   │   ├── prompt_builder.py
│   │   └── result_summarizer.py
│   ├── visualization/
│   │   └── chart_generator.py
│   └── utils/
│       ├── config.py
│       └── logging_config.py
├── prompts/
│   ├── text_to_sql.txt
│   └── result_summary.txt
├── tests/
├── docs/
├── data/.gitkeep
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

Les pages Streamlit appellent des fonctions de `src/` ; la logique métier n’est pas enfouie dans les pages.

## Rôle des modules

| Module | Responsabilité |
|---|---|
| `ingestion/file_loader.py` | CSV/Excel, encodage, séparateur/feuille, validation et métadonnées d’import. Préservation des identifiants textuels. |
| `ingestion/schema_detector.py` | Inférence prudente des types probables et signaux d’identifiants/dates sans mutation du DataFrame source. |
| `profiling/profiler.py` | Dimensions, complétude, distincts, statistiques descriptives, doublons. |
| `profiling/anomaly_detector.py` | Alertes explicables (dates atypiques, IQR, colonnes constantes, identifiants suspects), sans correction automatique. |
| `cleaning/cleaner.py` | Transformations prévisualisées, confirmées par l’utilisateur, avec copie brute et journal. |
| `database/duckdb_manager.py` | Connexion DuckDB en mémoire et enregistrement contrôlé du DataFrame dans `dataset`. |
| `database/sql_validator.py` | Parseur SQL, autorisation de lecture, contrôle table/colonnes/fonctions et interdiction multi-statements. |
| `database/query_executor.py` | Exécution des requêtes validées avec timeout, limites et erreurs présentées sans chemins/secrets internes. |
| `ai/llm_engine.py` | Abstraction fournisseur Groq d’abord, adaptateur Ollama ultérieur. Secrets uniquement via environnement. |
| `ai/prompt_builder.py` | Contexte basé sur schéma exact, valeurs d’exemple limitées, règles SQL et clarification d’ambiguïté. |
| `ai/result_summarizer.py` | Synthèse basée uniquement sur question, SQL exécuté, résultats contrôlés et limites connues. |
| `visualization/chart_generator.py` | Choix prudent de visualisations Plotly, ou tableau seul si un graphique serait trompeur. |
| `utils/config.py`, `logging_config.py` | Configuration et journaux sans secrets ni données sensibles superflues. |

## Flux de données et de contrôle

1. L’utilisateur importe explicitement un CSV/XLSX.
2. L’ingestion produit un DataFrame brut et des métadonnées ; elle n’impute rien.
3. Profilage et détection de schéma s’exécutent sur les données importées.
4. DuckDB expose une table de session `dataset`.
5. Pour une question, le prompt reçoit le schéma et un petit échantillon contrôlé ; Groq peut proposer un JSON structuré et du SQL.
6. Le parseur valide une seule requête de lecture et les références avant exécution.
7. DuckDB calcule les résultats ; limites de durée et de lignes sont appliquées.
8. Plotly visualise si les colonnes et cardinalités conviennent ; sinon le tableau reste la sortie.
9. Le résumeur reçoit les résultats calculés et les limites, jamais une permission d’inventer des statistiques.
10. Historique et exports de session omettent les clés API.

## Dépendances proposées

- **Python 3.11+** : runtime.
- **streamlit** : interface web multipage.
- **pandas** : DataFrame, import tabulaire et profilage.
- **openpyxl** : lecture de classeurs `.xlsx`.
- **duckdb** : moteur analytique local en mémoire.
- **sqlglot** : parseur et inspection de SQL avant DuckDB.
- **plotly** : visualisations interactives.
- **groq** : client du fournisseur LLM initial ; l’isoler derrière `llm_engine.py`.
- **python-dotenv** : chargement local de configuration depuis `.env`.
- **pytest** : tests unitaires et d’intégration.

Ne pas ajouter de SDK Ollama avant l’implémentation de ce fournisseur ; l’interface interne permet de l’ajouter ensuite. Éviter les bibliothèques de profilage lourdes et les outils PDF tant qu’un besoin confirmé ne les justifie pas.

## Ordre de développement et critères de validation

1. **Phase 0 — Audit/cadrage** : documents de données, ambiguïtés, architecture et questions métier. Livrables présents dans `docs/`.
2. **Phase 1 — Ingestion/profilage** : chargeur CSV/XLSX, schéma prudent, profilage et anomalies ; tests CP1252/UTF-8, délimiteurs, Excel, identifiants et CSV réel.
3. **Phase 2 — DuckDB/SQL** : table de session, validation AST, exécution bornée ; tests SELECT, références erronées, multi-statements et commandes interdites.
4. **Phase 3 — Text-to-SQL** : adaptateur Groq, sorties structurées, clarification, erreurs et timeouts ; valider les réponses contre des résultats de référence.
5. **Phase 4 — Visualisation/synthèse** : sélection Plotly, limites et synthèse traçable ; vérifier résultats vides, une ligne et plusieurs types de résultats.
6. **Phase 5 — Interface Streamlit** : assembler les pages et l’état de session pour le parcours complet.
7. **Phase 6 — Documentation/QA/soutenance** : tests fonctionnels, second dataset, sécurité, README, captures et scénario de démonstration.

Chaque phase doit être démontrable et testée avant la suivante. Aucun historique Git artificiel ne sera créé.
