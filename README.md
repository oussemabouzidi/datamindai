# DataMind AI

DataMind AI est une application web universitaire d’analyse exploratoire assistée par IA. Elle permet d’importer un fichier CSV ou Excel, d’en examiner la qualité, d’effectuer des transformations contrôlées, puis de poser des questions analytiques en langage naturel.

L’application utilise Python, Pandas, Streamlit, DuckDB, SQLGlot et Plotly. Un fournisseur de modèle de langage (Groq actuellement) peut proposer du SQL et rédiger une synthèse des résultats. Les calculs sont effectués par Python ou DuckDB : le modèle ne doit pas inventer les chiffres.

## Sommaire

- [Fonctionnement général](#fonctionnement-général)
- [Architecture du dépôt](#architecture-du-dépôt)
- [Flux détaillé des données](#flux-détaillé-des-données)
- [Sécurité et limites de l’IA](#sécurité-et-limites-de-lia)
- [Jeu de données fourni](#jeu-de-données-fourni)
- [Installation et lancement](#installation-et-lancement)
- [Configuration du modèle](#configuration-du-modèle)
- [Tests](#tests)
- [Documentation complémentaire](#documentation-complémentaire)

## Fonctionnement général

Le parcours utilisateur est le suivant :

1. **Accueil / Import** : importer un CSV ou un fichier XLSX. L’application détecte le format, le séparateur CSV et l’encodage parmi ceux pris en charge. Pour un classeur Excel, l’utilisateur peut choisir une feuille.
2. **Profilage** : examiner les dimensions, les types probables, les valeurs manquantes, les statistiques descriptives et les anomalies à vérifier.
3. **Nettoyage** : prévisualiser une transformation proposée, puis la confirmer. Les données brutes sont conservées et les opérations acceptées sont inscrites dans un journal.
4. **Dashboard** : consulter des indicateurs et des graphiques recalculés sur la version active du jeu.
5. **Assistant IA** : poser une question, examiner la requête SQL proposée et validée, puis consulter le tableau, le graphique éventuel, la synthèse et les limites.

L’interface est construite avec Streamlit. Les pages se trouvent dans `pages/`, tandis que les calculs et règles métier sont organisés dans `src/` afin de ne pas concentrer toute la logique dans l’interface.

## Architecture du dépôt

```text
DataMind-AI/
├── app.py                         # Point d’entrée et navigation multipage
├── pages/                         # Pages Streamlit
│   ├── 0_Accueil.py               # Import et choix de feuille Excel
│   ├── 1_Dashboard.py             # KPI, filtres et graphiques exploratoires
│   ├── 2_Data_Profiling.py        # Profil de qualité et alertes
│   ├── 3_Data_Cleaning.py         # Aperçus, confirmation et journal de nettoyage
│   └── 4_AI_Assistant.py         # Questions, SQL, résultats et synthèses
├── src/
│   ├── ingestion/                 # Lecture des fichiers et détection de schéma
│   ├── profiling/                 # Profilage et détection d’anomalies
│   ├── cleaning/                  # Transformations prévisualisées et journalisées
│   ├── database/                  # DuckDB, validation SQL et exécution contrôlée
│   ├── ai/                        # Prompts, fournisseur LLM et Text-to-SQL
│   ├── dashboard/                 # Calcul des indicateurs du tableau de bord
│   ├── visualization/             # Choix et production des graphiques Plotly
│   └── ui/                        # État de session et composants d’interface
├── prompts/                       # Instructions utilisées par les modèles
├── tests/                         # Tests unitaires des composants
├── docs/                          # Documentation fonctionnelle et technique
├── fichier-subvdeg-2025-au-format-data-gouv.csv
├── requirements.txt               # Dépendances Python
└── .env.example                   # Exemple de configuration sans secret
```

### Responsabilités des principaux modules

| Fichier ou dossier | Responsabilité |
| --- | --- |
| `app.py` | Configure Streamlit et enregistre les pages de navigation. |
| `src/ingestion/file_loader.py` | Charge CSV/XLSX, détecte l’encodage et le séparateur, vérifie le fichier et conserve les métadonnées d’import. |
| `src/ingestion/schema_detector.py` | Déduit des types probables (texte, identifiant, mesure, date, etc.) sans altérer les données d’origine. |
| `src/profiling/profiler.py` | Calcule les dimensions, la complétude, les valeurs distinctes et les statistiques descriptives. |
| `src/profiling/anomaly_detector.py` | Produit des alertes explicables, notamment sur les dates, les valeurs IQR, les colonnes constantes et les identifiants suspects. |
| `src/cleaning/cleaner.py` | Prépare les changements, vérifie qu’un aperçu est toujours à jour et journalise les transformations confirmées. |
| `src/database/duckdb_manager.py` | Gère la connexion DuckDB en mémoire et la table analytique `dataset`. |
| `src/database/sql_validator.py` | Analyse le SQL avec SQLGlot et applique les règles d’autorisation et de schéma. |
| `src/database/query_executor.py` | Exécute les requêtes validées avec des limites de durée et de résultats. |
| `src/ai/prompt_builder.py` | Assemble la question, le schéma et un contexte de données limité pour le modèle. |
| `src/ai/llm_engine.py` | Isole l’accès au fournisseur de modèle (Groq actuellement). |
| `src/ai/text_to_sql.py` | Vérifie le format JSON de la réponse, puis coordonne validation et exécution SQL. |
| `src/ai/result_summarizer.py` | Prépare une synthèse à partir des résultats réellement calculés et contrôle les affirmations numériques. |
| `src/visualization/chart_generator.py` | Détecte les types du résultat et choisit un graphique approprié, ou aucun graphique. |
| `src/ui/session_state.py` | Installe, met à jour ou efface le jeu actif dans la session Streamlit. |

## Flux détaillé des données

```mermaid
flowchart TD
    A[Import CSV ou XLSX] --> B[Lecture et validation]
    B --> C[Copie brute conservée en session]
    C --> D[Profilage et alertes]
    C --> E[Enregistrement DuckDB : dataset]
    C --> F[Aperçu de nettoyage]
    F -->|Après confirmation| G[Version transformée active]
    G --> E
    E --> H[Question en langage naturel]
    H --> I[Contexte : schéma et exemples limités]
    I --> J[LLM propose une réponse structurée et du SQL]
    J --> K[Validation SQL et contrôle du schéma]
    K -->|Requête autorisée| L[Exécution DuckDB bornée]
    L --> M[Tableau et export CSV]
    L --> N[Graphique Plotly éventuel]
    L --> O[Synthèse basée sur les résultats]
```

### 1. Import et conservation

L’import crée un DataFrame Pandas. Les valeurs CSV sont chargées comme texte afin de préserver les identifiants, les zéros initiaux et les chaînes telles qu’elles apparaissent dans le fichier. Le détecteur de schéma fournit ensuite des classifications probables ; il ne transforme pas le DataFrame brut.

L’application conserve une copie brute et une version active en mémoire. À la confirmation d’un nettoyage, la version transformée devient la source du Dashboard et de l’Assistant. La copie brute peut être restaurée. Un nouvel import remplace le contexte courant après confirmation. Les données ne sont pas écrites dans une base DuckDB persistante par défaut.

Pour les fichiers Excel, si un identifiant a déjà été stocké comme nombre dans le classeur, les chiffres ou zéros perdus avant l’import ne peuvent pas être reconstitués par l’application. Les identifiants doivent être stockés comme texte dans le fichier source.

### 2. Profilage et nettoyage

Le profilage calcule ses indicateurs à partir du jeu chargé : nombre de lignes et colonnes, valeurs manquantes, valeurs distinctes, doublons et statistiques descriptives. Le taux de complétude global correspond aux cellules non manquantes divisées par le nombre total de cellules. Les alertes (par exemple une valeur extrême selon IQR ou une date atypique) sont des signaux à vérifier, pas des preuves d’erreur.

Le nettoyage suit le principe **aperçu puis confirmation**. Une opération confirmée est journalisée avec son type et le nombre de cellules ou lignes concernées. Les identifiants ne sont pas convertis en flottants ni corrigés automatiquement. Les dates dont la signification est ambiguë restent à vérifier.

### 3. Assistant Text-to-SQL

Lorsqu’une question est posée :

1. L’application récupère le schéma exact de la table `dataset` et construit un contexte limité pour le modèle.
2. Le modèle renvoie une réponse structurée : statut, SQL éventuel, explication, type de graphique et demande de clarification éventuelle.
3. Le JSON est contrôlé. Si la demande est ambiguë ou hors périmètre, aucun SQL n’est exécuté.
4. Si le modèle propose du SQL, le validateur examine la requête et vérifie notamment qu’elle correspond au schéma et qu’elle est en lecture seule.
5. DuckDB exécute la requête autorisée. Le résultat est borné ; un résultat vide est traité comme tel.
6. L’interface affiche le statut, la requête, les résultats, l’export CSV et un graphique lorsque les colonnes le permettent.
7. La synthèse reçoit la question, la requête et un résumé limité des résultats. Elle ne remplace pas le calcul effectué par DuckDB.

La connexion LLM est encapsulée dans `src/ai/llm_engine.py`, ce qui limite la dépendance au fournisseur. L’application ne doit jamais exécuter directement du code produit par le modèle (`eval`/`exec`) et ne doit pas faire confiance au SQL avant validation.

### 4. Durée de vie des données

Les DataFrames, la table DuckDB et l’historique de questions vivent dans l’état de session Streamlit. Ils ne sont pas destinés à être conservés après la session et l’application ne stocke pas les fichiers importés sur disque. Le bouton **Effacer les données de cette session** ferme la connexion et vide l’état associé au jeu actif. La clé API ne doit pas être incluse dans l’historique ou les exports.

## Sécurité et limites de l’IA

- Seules des requêtes analytiques en lecture doivent pouvoir être exécutées. Les instructions d’écriture et d’administration sont rejetées.
- Une requête doit être limitée à un seul statement, au schéma disponible et aux fonctions autorisées par le validateur.
- L’exécution applique une durée maximale et une limite de lignes retournées ; ces limites ne remplacent pas une isolation de sécurité complète.
- Les erreurs présentées à l’utilisateur sont formulées sans chemins internes ni secrets.
- Un graphique est créé uniquement lorsque le résultat et ses types conviennent. Le tableau de résultats reste la référence ; aucune agrégation supplémentaire ne doit être inventée pour dessiner le graphique.
- Une synthèse de modèle peut se tromper. Les résultats SQL sont la source des chiffres, et les affirmations numériques de la synthèse font l’objet d’un contrôle logiciel. Pour une analyse importante, vérifier la requête et le tableau affichés.
- L’application est un assistant conversationnel d’analyse, pas un agent autonome qui décide ou modifie les données de lui-même.

## Jeu de données fourni

Le fichier de démonstration concerne les subventions aux associations de la commune de Manosque. L’audit local décrit **13 lignes et 16 colonnes**, dont trois colonnes entièrement vides (`rnaBeneficiaire`, `idRAE`, `dispositifAide`). Les identifiants `idAttribuant` et `idBeneficiaire` présentent notamment des valeurs sous forme de notation scientifique ; ces chaînes peuvent être altérées, mais il ne faut pas les reconstruire sans validation auprès de la source.

Le petit effectif et l’unique organisme attribuant observé limitent les conclusions à ce fichier. Une somme calculée décrit les lignes disponibles : elle ne prouve pas que toutes les aides de la commune sont présentes, que chaque versement a été payé, ni que les résultats s’appliquent à d’autres communes ou années. `referenceDecision` ne doit pas être supposée être une date, et `datesPeriodeVersement` doit rester du texte structuré tant que sa sémantique n’est pas confirmée.

La fiche [data.gouv.fr — SUBVENTIONS ASSOCIATIONS 2025](https://www.data.gouv.fr/datasets/subventions-associations-2025) décrit des subventions supérieures à 23 000 €, alors que le CSV fourni contient aussi des montants inférieurs à ce seuil. La fiche indique que la documentation détaillée du fichier est manquante. L’écart est donc documenté comme un point à vérifier.

Exemples de questions descriptives adaptées :

- Quel est le total, la moyenne ou la médiane des montants présents dans le fichier ?
- Quelles lignes comportent les montants les plus élevés ?
- Combien de noms de bénéficiaire distincts apparaissent ?
- Comment les montants observés se répartissent-ils selon `conditionsVersement` ?
- Quels champs sont incomplets ou constants dans cet extrait ?
- Quelles dates ou quels identifiants nécessitent une vérification ?

Pour les limites et les questions non fiables avec ce fichier seul, voir [docs/analytical_questions.md](docs/analytical_questions.md). Les résultats doivent être décrits comme ceux de l’extrait importé, sans généralisation statistique.

## Installation et lancement

Prérequis : Python 3.11 ou supérieur et `pip`.

Depuis la racine du projet, créez et activez un environnement virtuel :

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Sous macOS/Linux, remplacez l’activation par :

```bash
source .venv/bin/activate
```

Lancez l’application :

```bash
streamlit run app.py
```

Streamlit affiche ensuite l’adresse locale à ouvrir dans le navigateur.

## Configuration du modèle

L’application peut utiliser Groq pour générer du SQL et des synthèses. Copiez `.env.example` vers `.env`, puis renseignez `GROQ_API_KEY`. Le fichier `.env` est ignoré par Git ; ne publiez jamais une clé API.

Sans clé API, les fonctions d’import, de profilage, de nettoyage et de Dashboard restent utilisables. Les fonctions dépendant du modèle nécessitent une configuration valide. Les paramètres disponibles sont documentés dans `.env.example` : fournisseur, modèle et délai d’attente.

## Tests

Exécutez la suite avec :

```bash
python -m pytest -q
```

Les tests sont regroupés dans `tests/` et couvrent l’import, le profilage, le nettoyage, DuckDB, la validation SQL, le Text-to-SQL, la synthèse, l’état de session, le Dashboard et les graphiques. Le test du fichier fourni ne doit pas le modifier.

## Documentation complémentaire

- [Architecture et étapes du projet](docs/architecture.md)
- [Audit du CSV fourni](docs/dataset_audit.md)
- [Dictionnaire de données](docs/data_dictionary.md)
- [Questions analytiques et limites](docs/analytical_questions.md)
- [Sécurité SQL](docs/sql_security.md)
- [Flux Text-to-SQL](docs/text_to_sql.md)
- [Synthèse des résultats](docs/result_summarizer.md)
- [Visualisations](docs/visualization.md)
- [Interface et état de session](docs/interface.md)

Pour les fonctions principales, l’exemple d’import depuis Python est :

```python
from src.ingestion.file_loader import load_dataset
from src.ingestion.schema_detector import detect_schema

dataframe, metadata = load_dataset("fichier.csv")
schema = detect_schema(dataframe)
```

Le DataFrame représente les données importées ; `metadata` décrit le fichier et `schema` contient des classifications probables, pas une conversion automatique des valeurs.
